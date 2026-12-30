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
    /* Each part begins on a page of its own, as far behind its beginning as the part before ended in the file, so the file
       has no gaps. The page of the first one begins with the head of the file, which nobody loads. */
    . = 0x200000 + SIZEOF_HEADERS;
    six_boot_start = .;
    .note.six : { KEEP(*(.note.six)) } :boot :note
    .boot : { KEEP(*(.boot)) } :boot
    six_boot_end = . & 4095;
    .tables (NOLOAD) : { *(.boot.tables) } :boot
    . = ALIGN(4096) + six_boot_end;

    . += OFFSET;
    six_text_start = . & ~4095;
    .text : AT(ADDR(.text) - OFFSET) { *(.text.entry) *(.text .text.*) } :text
    . = ALIGN(4096) + (. & 4095);
    six_rodata_start = . & ~4095;
    .rodata : AT(ADDR(.rodata) - OFFSET) { *(.rodata .rodata.*) } :rodata
    . = ALIGN(4096) + (. & 4095);
    six_data_start = . & ~4095;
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
