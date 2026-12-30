// SPDX-License-Identifier: MPL-2.0

// The first instructions, and the way into and out of the core. Everything else is Foundation.

#define OFFSET 0xffffffff80000000
#define FRAME 176
#define CALL 256

// The fields of machine.Processor that this file uses.
#define FRAME_END 0
#define STACK 8
#define SAVED 16
#define ENTRY 32
#define OWN_FROM 40
#define OWN_END 48
#define NOTE 56
#define SHORT_ENTRY 64
#define TASK_STACK 76

.section .note.six, "a", @note
    .long 4, 4, 18
    .asciz "Xen"
    .long six_boot

// A boot program of the PVH kind starts here: 32 bits, no pages, %ebx points at what it found.
.section .boot, "awx"
.code32
.global six_boot
six_boot:
    cli
    cld
    mov $early_stack, %esp
    movl $(low_table + 3), top_table
    movl $(low_table + 3), top_table + 256 * 8
    movl $(high_table + 3), top_table + 511 * 8
    movl $(first_gigabyte + 3), low_table
    movl $(first_gigabyte + 3), high_table + 510 * 8
    mov $first_gigabyte, %edi
    mov $0x83, %eax
    mov $512, %ecx
1:  mov %eax, (%edi)
    add $0x200000, %eax
    add $8, %edi
    loop 1b

    call long_mode
    lgdt early_segments_pointer
    ljmp $8, $1f

.code64
1:  xor %eax, %eax
    mov %eax, %ds
    mov %eax, %es
    mov %eax, %ss
    mov %eax, %fs
    mov %eax, %gs
    mov %ebx, %edi
    movabs $six_stack_end, %rsp
    movabs $six_started, %rax
    jmp *%rax

// The other processors begin here with 16 bits. The core copies these bytes to the first megabyte.
.section .rodata.low, "a"
.code16
.global six_low_start, six_low_end
six_low_start:
    cli
    cld
    mov %cs, %ax
    mov %ax, %ds
    lgdtl low_pointer - six_low_start
    mov $1, %eax
    mov %eax, %cr0
    data32 ljmp $24, $joining
.balign 8
low_pointer:
    .word 31
    .long early_segments
six_low_end:

.section .boot, "awx"
.code32
joining:
    mov $16, %eax
    mov %eax, %ds
    mov %eax, %es
    mov %eax, %ss
    mov $early_stack, %esp
    call long_mode
    ljmp $8, $1f
.code64
1:  xor %eax, %eax
    mov %eax, %ds
    mov %eax, %es
    mov %eax, %ss
    mov %eax, %fs
    mov %eax, %gs
    movabs $six_joined, %rax
    jmp *%rax

.code32
long_mode:
    mov %cr4, %eax
    or $0x6a0, %eax                 // PAE, PGE, FXSAVE, vector exceptions
    mov %eax, %cr4
    mov $0xc0000080, %ecx
    rdmsr
    or $0x901, %eax                 // SYSCALL, 64 bits, no-execute
    wrmsr
    mov $top_table, %eax
    mov %eax, %cr3
    mov $0x80050033, %eax           // pages, write protection, native x87 errors
    mov %eax, %cr0
    ret

.balign 8
early_segments:
    .quad 0, 0x00af9a000000ffff, 0x00cf92000000ffff, 0x00cf9a000000ffff
early_segments_pointer:
    .word 31
    .long early_segments
.balign 16
    .skip 64
early_stack:

// The first tables of pages. The loader empties them, as it does with all that the file only names.
.section .boot.tables, "aw", @nobits
.balign 4096
top_table: .skip 4096
low_table: .skip 4096
high_table: .skip 4096
first_gigabyte: .skip 4096

.section .bss.stack, "aw", @nobits
.balign 4096
.global six_stack_guard, six_stack_end, six_fault_stack_end
six_stack_guard: .skip 4096
    .skip 16384
six_stack_end:
    .skip 4096
six_fault_stack_end:

.section .text.entry, "ax"
.code64
six_started:
    xor %ebp, %ebp
    call six_main
    jmp leave

// Another processor is here. The core left the tables and the stack for it, one at a time.
six_joined:
    mov six_next_tables(%rip), %rax
    mov %rax, %cr3
    mov six_next_stack(%rip), %rsp
    xor %ebp, %ebp
    call six_join
    jmp leave

// A program calls the core. The processor saved nothing but the address and the flags.
.balign 64
.global six_call_entry
six_call_entry:
    swapgs
    mov %rsp, %gs:SAVED
    mov %gs:FRAME_END, %rsp
    cmp %gs:OWN_FROM, %rcx
    jb foreign
    cmp %gs:OWN_END, %rcx
    jae foreign
    push $0x1b
    push %gs:SAVED
    push %r11
    push $0x23
    push %rcx
    push $0
    push $CALL
save:
    push %rax
    push %rbx
    push %rcx
    push %rdx
    push %rsi
    push %rdi
    push %rbp
    push %r8
    push %r9
    push %r10
    push %r11
    push %r12
    push %r13
    push %r14
    push %r15
    mov %rsp, %rdi
    mov %gs:STACK, %rsp
    xor %ebp, %ebp
    cld
    call six_enter

// Continues the thread whose saved registers begin at %rax.
leave:
    mov %rax, %rsp
    lea FRAME(%rax), %rcx
    mov %rcx, %gs:FRAME_END
    mov %rcx, %gs:TASK_STACK
    pop %r15
    pop %r14
    pop %r13
    pop %r12
    pop %r11
    pop %r10
    pop %r9
    pop %r8
    pop %rbp
    pop %rdi
    pop %rsi
    pop %rdx
    pop %rcx
    pop %rbx
    pop %rax
    cmpl $0, six_guards(%rip)
    jne empty
emptied:
    cmpl $CALL, (%rsp)
    jne 1f
    mov 16(%rsp), %rcx
    mov 32(%rsp), %r11
    mov 40(%rsp), %rsp
    swapgs
    sysretq
1:  add $16, %rsp
    swapgs
    iretq

// Empties the buffers of the processor, which may still have something of the core. The way below for the
// requests of another system has nothing that the program does not know.
empty:
    verw data_segment(%rip)
    jmp emptied
data_segment:
    .word 16

// The request is for another system, so the program answers it itself. Its own part finds all registers
// as they were. The short way back loses the address in %rcx, so a thread that wants it has a place in its
// memory where that goes.
foreign:
    mov %gs:NOTE, %rsp
    test %rsp, %rsp
    jz 1f
    mov %rcx, (%rsp)
    mov %gs:SHORT_ENTRY, %rcx
    mov %gs:SAVED, %rsp
    swapgs
    sysretq
1:  mov %gs:FRAME_END, %rsp
    push $0x1b
    push %gs:SAVED
    push %r11
    push $0x23
    push %gs:ENTRY
    swapgs
    iretq

// An interrupt or a fault. Those of the core itself stay on the stack that they came in on.
interrupted:
    testb $3, 24(%rsp)
    jz own_fault
    swapgs
    lfence
    jmp save
own_fault:
    lfence
    push %rax
    push %rbx
    push %rcx
    push %rdx
    push %rsi
    push %rdi
    push %rbp
    push %r8
    push %r9
    push %r10
    push %r11
    push %r12
    push %r13
    push %r14
    push %r15
    mov %rsp, %rdi
    mov %rsp, %rbp
    and $-16, %rsp
    cld
    call six_own_fault
    mov %rbp, %rsp
    pop %r15
    pop %r14
    pop %r13
    pop %r12
    pop %r11
    pop %r10
    pop %r9
    pop %r8
    pop %rbp
    pop %rdi
    pop %rsi
    pop %rdx
    pop %rcx
    pop %rbx
    pop %rax
    add $16, %rsp
    iretq

.balign 16
.global six_vectors
six_vectors:
.set vector, 0
.rept 256
    .balign 16
    .if !((vector == 8) || ((vector >= 10) && (vector <= 14)) || (vector == 17) || (vector == 21) || (vector == 29) || (vector == 30))
    push $0
    .endif
    push $vector
    .if (vector == 2) || (vector == 8) || (vector == 18)
    jmp own_fault
    .else
    jmp interrupted
    .endif
    .set vector, vector + 1
.endr

// Reads the word at %rdi into the place at %rsi. Gives 0, or 1 when the address does not answer:
// the fault then continues at six_probe_failed.
.global six_probe, six_probe_read, six_probe_failed
six_probe:
six_probe_read:
    mov (%rdi), %rax
    mov %rax, (%rsi)
    xor %eax, %eax
    ret
six_probe_failed:
    mov $1, %eax
    ret

// Loads the segments at %rdi and the task at %si.
.global six_load_segments
six_load_segments:
    lgdt (%rdi)
    ltr %si
    mov $0x10, %eax
    mov %eax, %ss
    pushq $8
    lea 1f(%rip), %rax
    push %rax
    lretq
1:  ret

// Forgets where the functions of a guest return to, before the core returns from its own.
.macro forget_returns
    mov $16, %eax
1:  call 2f
    int3
2:  call 3f
    int3
3:  add $16, %rsp
    dec %eax
    jnz 1b
    lfence
.endm

.macro keep_registers
    push %rbx
    push %rbp
    push %r12
    push %r13
    push %r14
    push %r15
.endm

.macro take_registers
    pop %r15
    pop %r14
    pop %r13
    pop %r12
    pop %rbp
    pop %rbx
.endm

// The registers of a guest lie at %rdi in the order of their numbers, but without the stack.
.macro load_guest
    mov 8(%rdi), %rcx
    mov 16(%rdi), %rdx
    mov 24(%rdi), %rbx
    mov 40(%rdi), %rbp
    mov 48(%rdi), %rsi
    mov 64(%rdi), %r8
    mov 72(%rdi), %r9
    mov 80(%rdi), %r10
    mov 88(%rdi), %r11
    mov 96(%rdi), %r12
    mov 104(%rdi), %r13
    mov 112(%rdi), %r14
    mov 120(%rdi), %r15
    mov 56(%rdi), %rdi
.endm

// Puts them back to where %rax points, and leaves nothing of them in the registers.
.macro save_guest
    mov %rcx, 8(%rax)
    mov %rdx, 16(%rax)
    mov %rbx, 24(%rax)
    mov %rbp, 40(%rax)
    mov %rsi, 48(%rax)
    mov %rdi, 56(%rax)
    mov %r8, 64(%rax)
    mov %r9, 72(%rax)
    mov %r10, 80(%rax)
    mov %r11, 88(%rax)
    mov %r12, 96(%rax)
    mov %r13, 104(%rax)
    mov %r14, 112(%rax)
    mov %r15, 120(%rax)
    xor %ecx, %ecx
    xor %edx, %edx
    xor %ebx, %ebx
    xor %ebp, %ebp
    xor %esi, %esi
    xor %edi, %edi
    xor %r8d, %r8d
    xor %r9d, %r9d
    xor %r10d, %r10d
    xor %r11d, %r11d
    xor %r12d, %r12d
    xor %r13d, %r13d
    xor %r14d, %r14d
    xor %r15d, %r15d
.endm

// Runs the guest whose registers lie at %rdi. %rsi says whether its block was entered here before. Gives 0
// when it stopped, and 1 when the processor refused to begin.
.global six_enter_intel, six_left_intel
six_enter_intel:
    keep_registers
    push %rdi
    mov $0x6c14, %eax
    vmwrite %rsp, %rax
    cmpl $0, six_guards(%rip)
    je 1f
    verw data_segment(%rip)
1:  test %rsi, %rsi
    mov (%rdi), %rax
    load_guest
    jnz 1f
    vmlaunch
    jmp 2f
1:  vmresume
2:  pop %rax
    mov $1, %eax
    take_registers
    ret
six_left_intel:
    push %rax
    mov 8(%rsp), %rax
    save_guest
    pop (%rax)
    pop %rax
    forget_returns
    xor %eax, %eax
    take_registers
    ret

// Runs the guest whose registers lie at %rdi and whose block at %rsi, until it stops. This processor keeps
// some registers of its own in the frame at %rdx. No interrupt of any kind comes before they are back.
.global six_enter_amd
six_enter_amd:
    keep_registers
    push %rdi
    push %rdx
    clgi
    mov %rdx, %rax
    vmsave %rax
    mov %rsi, %rax
    vmload %rax
    sti
    load_guest
    vmrun %rax
    vmsave %rax
    pop %rax
    vmload %rax
    cli
    stgi
    pop %rax
    save_guest
    forget_returns
    take_registers
    ret
