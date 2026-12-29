// SPDX-License-Identifier: MPL-2.0

// The way in from the firmware, the way back into it for a request, and the way out to the core. The
// firmware of UEFI passes numbers like Windows: in %rcx, %rdx, %r8, %r9, and then on the stack.

.text
.global six_boot_start
six_boot_start:
    push %rbp
    mov %rsp, %rbp
    push %rsi
    push %rdi
    push %rbx
    push %r12
    push %r13
    push %r14
    push %r15
    sub $168, %rsp
    and $-16, %rsp
    movaps %xmm6, 0(%rsp)
    movaps %xmm7, 16(%rsp)
    movaps %xmm8, 32(%rsp)
    movaps %xmm9, 48(%rsp)
    movaps %xmm10, 64(%rsp)
    movaps %xmm11, 80(%rsp)
    movaps %xmm12, 96(%rsp)
    movaps %xmm13, 112(%rsp)
    movaps %xmm14, 128(%rsp)
    movaps %xmm15, 144(%rsp)
    mov %rcx, %rdi
    mov %rdx, %rsi
    lea six_boot_image(%rip), %rdx
    mov %rsp, six_boot_back(%rip)
    mov %rbp, six_boot_frame(%rip)
    call six_boot_begin

// The loader gives up and hands %rax back to the firmware, wherever it was.
six_boot_leave_now:
    mov six_boot_back(%rip), %rsp
    movaps 0(%rsp), %xmm6
    movaps 16(%rsp), %xmm7
    movaps 32(%rsp), %xmm8
    movaps 48(%rsp), %xmm9
    movaps 64(%rsp), %xmm10
    movaps 80(%rsp), %xmm11
    movaps 96(%rsp), %xmm12
    movaps 112(%rsp), %xmm13
    movaps 128(%rsp), %xmm14
    movaps 144(%rsp), %xmm15
    mov six_boot_frame(%rip), %rbp
    lea -56(%rbp), %rsp
    pop %r15
    pop %r14
    pop %r13
    pop %r12
    pop %rbx
    pop %rdi
    pop %rsi
    pop %rbp
    ret

.global six_boot_leave
six_boot_leave:
    mov %rdi, %rax
    jmp six_boot_leave_now

// Calls the firmware: a function, and a list of eight numbers, of which it takes as many as it wants.
.global six_boot_ask
six_boot_ask:
    push %rbp
    mov %rsp, %rbp
    sub $64, %rsp
    and $-16, %rsp
    mov %rdi, %rax
    mov %rsi, %r10
    .irp at, 32, 40, 48, 56
    mov \at(%r10), %r11
    mov %r11, \at(%rsp)
    .endr
    mov 0(%r10), %rcx
    mov 8(%r10), %rdx
    mov 16(%r10), %r8
    mov 24(%r10), %r9
    call *%rax
    leave
    ret

// Goes to the core, which starts with 32 bits and without pages: where these instructions were copied
// to, where the core begins, and what it is told in %ebx. All of them lie in the first 4 GB.
.global six_boot_go
six_boot_go:
    cli
    cld
    mov %edx, %ebx
    mov %esi, %ebp
    lea (six_boot_segments - six_boot_low)(%rdi), %rax
    mov %rax, (six_boot_pointer - six_boot_low + 2)(%rdi)
    lgdt (six_boot_pointer - six_boot_low)(%rdi)
    lea (six_boot_narrow - six_boot_low)(%rdi), %rax
    push $8
    push %rax
    lretq

.global six_boot_copy_low
six_boot_copy_low:
    lea six_boot_low(%rip), %rsi
    mov $(six_boot_low_end - six_boot_low), %ecx
    rep movsb
    ret

// These bytes run at another place, so they name nothing by its address.
.section .rodata.low, "a"
.balign 16
six_boot_low:
six_boot_segments:
    .quad 0
    .quad 0x00cf9b000000ffff
    .quad 0x00cf93000000ffff
six_boot_pointer:
    .word 23
    .quad 0
.code32
six_boot_narrow:
    mov $16, %eax
    mov %eax, %ds
    mov %eax, %es
    mov %eax, %ss
    mov %eax, %fs
    mov %eax, %gs
    mov $0x11, %eax
    mov %eax, %cr0
    mov $0xc0000080, %ecx
    xor %eax, %eax
    xor %edx, %edx
    wrmsr
    mov %eax, %cr4
    mov %eax, %cr3
    jmp *%ebp
six_boot_low_end:

.bss
.balign 8
six_boot_back: .quad 0
six_boot_frame: .quad 0
