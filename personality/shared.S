// SPDX-License-Identifier: MPL-2.0

// The library that Linux lays into every process, so that a clock can be read without a request. Its
// functions run as code of the program: what they cannot answer they ask with a request like any other.
// The addresses in its tables count from its beginning, as a loader expects them.

#define CLOCK 0x7f000018
#define SECOND 1000000000

.section .shared, "ax"
.balign 4096
.global six_linux_library
six_linux_library:
base:
    .byte 0x7f, 'E', 'L', 'F', 2, 1, 1, 0, 0, 0, 0, 0, 0, 0, 0, 0
    .short 3, 62
    .long 1
    .quad 0, 64, 0
    .long 0
    .short 64, 56, 3, 64, 0, 0

    // All of it in one piece, its tables, and its name.
    .long 1, 5
    .quad 0, 0, 0, end - base, end - base, 4096
    .long 2, 4
    .quad dynamic - base, dynamic - base, dynamic - base, dynamicEnd - dynamic, dynamicEnd - dynamic, 8
    .long 0x6474e551, 6
    .quad 0, 0, 0, 0, 0, 16

.balign 8
dynamic:
    .quad 14, soName - texts
    .quad 4, hash - base
    .quad 5, texts - base
    .quad 6, symbols - base
    .quad 10, textsEnd - texts
    .quad 11, 24
    .quad 0x6ffffff0, versions - base
    .quad 0x6ffffffc, definitions - base
    .quad 0x6ffffffd, 2
    .quad 0, 0
dynamicEnd:

.macro symbol name, function
    .long \name - texts
    .byte 0x12, 0
    .short 1
    .quad \function - base, \function\()End - \function
.endm

.balign 8
symbols:
    .quad 0, 0, 0
    symbol gettimeName, gettime
    symbol timeofdayName, timeofday
    symbol timeName, seconds
    symbol getresName, getres
    symbol getcpuName, getcpu
    // The version itself is a symbol as well.
    .long versionName - texts
    .byte 0x11, 0
    .short 0xfff1
    .quad 0, 0

// One chain with all symbols: there are too few for more.
.balign 8
hash:
    .long 1, 7
    .long 1
    .long 0, 2, 3, 4, 5, 6, 0

versions:
    .short 0, 2, 2, 2, 2, 2, 2

.balign 8
definitions:
    // The library, and the version that all functions have. The numbers are the hashes of both names.
    .short 1, 1, 1, 1
    .long 0x0deebfa1, 20, 28
    .long soName - texts, 0
    .short 1, 0, 2, 1
    .long 0x03ae75f6, 20, 0
    .long versionName - texts, 0

texts:
    .byte 0
soName: .asciz "linux-vdso.so.1"
versionName: .asciz "LINUX_2.6"
gettimeName: .asciz "__vdso_clock_gettime"
timeofdayName: .asciz "__vdso_gettimeofday"
timeName: .asciz "__vdso_time"
getresName: .asciz "__vdso_clock_getres"
getcpuName: .asciz "__vdso_getcpu"
textsEnd:

// The nanoseconds since the start go to %rax. %rcx and %rdx are used.
.macro sinceStart
    rdtsc
    shl $32, %rdx
    or %rdx, %rax
    mulq six_linux_scale
    shrd $32, %rdx, %rax
.endm

// Divides %rax by a second: the seconds go to %rdx and the rest to %rax. %rcx is used.
.macro split
    mov %rax, %r8
    shr $9, %rax
    mov $0x44b82fa09b5a53, %rcx
    mul %rcx
    shr $11, %rdx
    imul $SECOND, %rdx, %rcx
    mov %r8, %rax
    sub %rcx, %rax
.endm

.balign 64
gettime:
    // The clocks that only count from the start or from 1970, exact ones and those that may be old.
    cmp $11, %edi
    ja 2f
    mov $0x8f3, %eax
    bt %edi, %eax
    jnc 2f
    // Not before what the program did until now.
    lfence
    sinceStart
    mov $0x821, %ecx
    bt %edi, %ecx
    jnc 1f
    add CLOCK, %rax
1:  split
    mov %rdx, (%rsi)
    mov %rax, 8(%rsi)
    xor %eax, %eax
    ret
2:  mov $228, %eax
    syscall
    ret
gettimeEnd:

.balign 32
timeofday:
    test %rdi, %rdi
    jz 1f
    lfence
    sinceStart
    add CLOCK, %rax
    split
    mov %rdx, (%rdi)
    // Microseconds: the rest is below a second, so 32 bits of it are enough.
    mov %eax, %eax
    imul $274877907, %rax, %rax
    shr $38, %rax
    mov %rax, 8(%rdi)
1:  test %rsi, %rsi
    jz 2f
    movq $0, (%rsi)
2:  xor %eax, %eax
    ret
timeofdayEnd:

// Seconds change rarely, so the last answer stays. It holds from the tick where its second begins for the
// ticks of a second. Both are a little late, never early, so that no other clock is behind this one.
.balign 32
seconds:
    rdtsc
    shl $32, %rdx
    or %rdx, %rax
    mov lastSecond(%rip), %rcx
    mov six_linux_second_ticks, %rdx
    mov %rcx, %r8
    sub six_linux_second_first, %r8
    imul %rdx, %r8
    add six_linux_second_begin, %r8
    mov %rax, %r9
    sub %r8, %r9
    cmp %rdx, %r9
    jae 2f
    mov %rcx, %rax
1:  test %rdi, %rdi
    jz 3f
    mov %rax, (%rdi)
3:  ret
2:  mulq six_linux_scale
    shrd $32, %rdx, %rax
    add CLOCK, %rax
    split
    mov %rdx, %rax
    mov %rax, lastSecond(%rip)
    jmp 1b
secondsEnd:

.balign 32
getres:
    cmp $11, %edi
    ja 1f
    mov $0x8f3, %eax
    bt %edi, %eax
    jnc 1f
    xor %eax, %eax
    test %rsi, %rsi
    jz 2f
    movq $0, (%rsi)
    movq $1, 8(%rsi)
2:  ret
1:  mov $229, %eax
    syscall
    ret
getresEnd:

.balign 32
getcpu:
    // The core keeps the number of the processor where these instructions find it.
    testl $1, six_linux_quick_number
    jz 3f
    .byte 0xf3, 0x0f, 0xc7, 0xf9 // rdpid %rcx, which old assemblers do not know
4:  test %rdi, %rdi
    jz 1f
    mov %ecx, (%rdi)
1:  test %rsi, %rsi
    jz 2f
    movl $0, (%rsi)
2:  xor %eax, %eax
    ret
3:  rdtscp
    jmp 4b
getcpuEnd:
.balign 4096
end:

.section .bss.shared, "aw", @nobits
.balign 8
lastSecond:
    .skip 8

.section .note.GNU-stack, "", @progbits
