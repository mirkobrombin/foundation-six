// SPDX-License-Identifier: MPL-2.0

// Where a request for Linux arrives, on the stack of the program and with all of its registers. The
// place of the thread, which %gs names, has a stack for our part.

#define USER_STACK 8
#define PART_STACK 16
#define TLS 24
#define NOTE_AT 32
#define FRAME 128
#define RESUME 72
// What is only used after the alert has been looked at.
#define SPARE 80
#define PART_ROOM 0x1f000
// The old registers, those of 128, 256, and 512 bits.
#define VECTORS 0xe7

.section .text.entry, "ax"
.global six_linux_entry, six_linux_short_entry, six_linux_return, six_linux_continue, six_linux_enter, six_linux_switch
.balign 64
six_linux_short_entry:
    mov %gs:NOTE_AT, %rcx
    mov (%rcx), %rcx
six_linux_entry:
    mov %rsp, %gs:USER_STACK
    mov %gs:PART_STACK, %rsp
    push %gs:USER_STACK
    push %r11
    push %rcx
    push %r15
    push %r14
    push %r13
    push %r12
    push %rbp
    push %rbx
    push %r9
    push %r8
    push %r10
    push %rdx
    push %rsi
    push %rdi
    push %rax
    mov %rsp, %rdi
    xor %ebp, %ebp
    cld
    call six_linux_request
    test %eax, %eax
    jnz six_linux_resume
six_linux_return:
    pop %rax
    pop %rdi
    pop %rsi
    pop %rdx
    pop %r10
    pop %r8
    pop %r9
    pop %rbx
    pop %rbp
    pop %r12
    pop %r13
    pop %r14
    pop %r15
    pop %rcx
    pop %r11
    pop %rsp
    jmp *%rcx

// Goes on with every register, for the processor takes the last ones from the area.
six_linux_resume:
    pop %rax
    pop %rdi
    pop %rsi
    pop %rdx
    pop %r10
    pop %r8
    pop %r9
    pop %rbx
    pop %rbp
    pop %r12
    pop %r13
    pop %r14
    pop %r15
    pop %rcx
    pop %r11
    mov %gs:RESUME, %rsp
    iretq

// Where a thread goes on that was alerted while it ran the program, or that had a fault.
.global six_linux_alert
.balign 16
six_linux_alert:
    mov %rsp, %gs:USER_STACK
    mov %rax, %gs:SPARE
    mov %gs:PART_STACK, %rax
    sub %rsp, %rax
    cmp $PART_ROOM, %rax
    mov %gs:SPARE, %rax
    // With a fault in our part, the registers of the program still lie at the start of its stack.
    jb 1f
    mov %gs:PART_STACK, %rsp
1:  and $-16, %rsp
    push %gs:USER_STACK
    push %r11
    push %rcx
    push %r15
    push %r14
    push %r13
    push %r12
    push %rbp
    push %rbx
    push %r9
    push %r8
    push %r10
    push %rdx
    push %rsi
    push %rdi
    push %rax
    mov %rsp, %rdi
    xor %ebp, %ebp
    cld
    call six_linux_alerted
    jmp six_linux_resume

// Gives up a request in the middle: %rdi has the registers of the program.
.global six_linux_abandon
six_linux_abandon:
    mov %rdi, %rsp
    xor %ebp, %ebp
    call six_linux_abandoned
    test %eax, %eax
    jnz six_linux_resume
    jmp six_linux_return

// Goes on with the registers at %rdi, which are those of a request that was answered in the meantime.
.global six_linux_go_on
six_linux_go_on:
    mov %rdi, %rsp
    xor %ebp, %ebp
    call six_linux_went_on
    test %eax, %eax
    jnz six_linux_resume
    jmp six_linux_return

// The vector registers of the parent stay here while its thread plays a child.
.global six_linux_save_vectors, six_linux_give_vectors
six_linux_save_vectors:
    mov $VECTORS, %eax
    xor %edx, %edx
    xsave64 vectors(%rip)
    ret
six_linux_give_vectors:
    mov $VECTORS, %eax
    xor %edx, %edx
    xrstor64 vectors(%rip)
    ret

.section .bss, "aw", @nobits
.balign 64
vectors:
    .skip 2752
.section .text.entry, "ax"

// A new thread, or the thread of a new process. %rdi has its place, and its registers lie below that.
six_linux_continue:
    lea -FRAME(%rdi), %rsp
    wrgsbase %rdi
    mov TLS(%rdi), %rax
    wrfsbase %rax
    xor %ebp, %ebp
    call six_linux_begun
    jmp six_linux_return

// Goes on with a function on another stack: %rdi has the stack, %rsi the function, %rdx its number.
six_linux_switch:
    mov %rdi, %rsp
    mov %rdx, %rdi
    xor %ebp, %ebp
    call *%rsi
    ud2

// The first instruction of a program: %rdi has its address, %rsi the stack.
six_linux_enter:
    mov %rsi, %rsp
    mov %rdi, %rcx
    xor %eax, %eax
    xor %ebx, %ebx
    xor %edx, %edx
    xor %esi, %esi
    xor %edi, %edi
    xor %ebp, %ebp
    xor %r8d, %r8d
    xor %r9d, %r9d
    xor %r10d, %r10d
    xor %r11d, %r11d
    xor %r12d, %r12d
    xor %r13d, %r13d
    xor %r14d, %r14d
    xor %r15d, %r15d
    jmp *%rcx

// The end of a thread. %rdi has the number that says that its stack is in use: from the moment when
// it is 0, another thread may have the stack, so nothing touches it any more.
.global six_linux_leave
six_linux_leave:
    movl $0, (%rdi)
    mov $11, %eax
    xor %edi, %edi
    syscall
    ud2
