/* SPDX-License-Identifier: MPL-2.0 */

/* The core lies at 2 MB of the machine's memory and runs in the last 2 GB of the address space. */
ENTRY(six_boot)
OFFSET = 0xffffffff80000000;

PHDRS {
    note PT_NOTE FLAGS(4);
    boot PT_LOAD FLAGS(7);
    text PT_LOAD FLAGS(5);
    rodata PT_LOAD FLAGS(4);
    data PT_LOAD FLAGS(6);
}

SECTIONS {
    . = 0x200000;
    six_boot_start = .;
    .note.six : { KEEP(*(.note.six)) } :boot :note
    .boot : { KEEP(*(.boot)) } :boot
    .tables (NOLOAD) : { *(.boot.tables) } :boot
    . = ALIGN(4096);

    . += OFFSET;
    six_text_start = .;
    .text : AT(ADDR(.text) - OFFSET) { *(.text.entry) *(.text .text.*) } :text
    . = ALIGN(4096);
    six_rodata_start = .;
    .rodata : AT(ADDR(.rodata) - OFFSET) { *(.rodata .rodata.*) } :rodata
    . = ALIGN(4096);
    six_data_start = .;
    .got : AT(ADDR(.got) - OFFSET) { *(.got .got.plt) } :data
    .data : AT(ADDR(.data) - OFFSET) { *(.data .data.*) } :data
    .bss : AT(ADDR(.bss) - OFFSET) { *(.bss .bss.*) *(COMMON) } :data
    . = ALIGN(4096);
    six_end = .;

    /* The names of the functions are a tenth of the file and nobody loads them. Without this line they come back. */
    /DISCARD/ : { *(.symtab) *(.strtab) }
    .shstrtab 0 : { *(.shstrtab) }
    /DISCARD/ : { *(.debug_* .comment .eh_frame .eh_frame.* .note.*) }
}
