# Design of the core

This page describes the core. Everything on it exists, unless a line says that it does not yet.

## The way in and out

Each thread owns one frame of memory: its registers, its place in the queues, and its vector registers.
The core has one stack for each processor and none for a thread. An entry saves the registers into the
thread, runs one function to its end, and continues some thread. Interrupts stay off meanwhile, so an
operation has to be short. A long one does a part, saves how far it got, and starts again.

The core never uses an address of a program. It looks the address up in the tables and goes through its
own view of memory, and the processor refuses everything else.

## Processors

Each processor has a queue of ready threads for each of 32 priorities. The thread with the highest
priority runs, threads of one priority take turns of 4 milliseconds, and no timer runs when nobody else
is ready. A thread that wakes up goes to the processor where it last ran, or to an idle one. An idle
processor takes work from the others.

A call through a door moves the processor to the listener without a queue. The listener runs with the
priority and the turn of the caller until it answers.

A thread becomes visible to other processors only after all its registers are in its frame.

Locks are taken in this order: purse, program, door, waiting place, queue of a processor, pool of frames.

## Doors

A door is the only object that threads wait at for other programs. It takes calls, which wait for an answer, and
notes, which are bits that add up and never wait. Interrupts and timers send notes, so one listener can wait for
everything. The mark on a gate tells the listener who calls. When a gate comes back as a handle, whoever serves its
door can read the mark, and nobody else can.

A program can leave a note and wait at its own door in one request. When it really has to wait, whoever hears the
note goes on at once on the same processor, as with a call, unless the processor where it was looks for work already.

A call waits at a door until somebody listens there, also when the program that served it failed and the next one is
still to come. `CallNow` does not wait for the next one: it ends with `Gone` as soon as nobody serves the door, and
also when the one who serves fails before it took the call. Only the core knows this without a race.

A timer leaves bits through a gate at a date, once or again and again. Its sleepers and the threads that
give up at some time share one heap for each processor.

When a program ends, everybody who waits for it goes on with an error.

## Tokens

A token names a number of 32 bits in shared memory, and some of its bits. When the last handle of the token is
gone, the core sets these bits and wakes whoever waits for the number. It does not matter how the handle went:
a program dropped it, left, failed, or lost its purse. So a program that reads a pipe or waits for another one
needs nothing but the memory that both share, and it can wait for many such numbers at once.

## Orders

An order goes to all programs that a purse pays for, also through the purses in it. It ends them, halts them, or lets
them go on, and it carries some bits, for example one that stands for the key that interrupts. A program that said it
hears one of the bits finds it in its memory and decides by itself. All others do as they are told, so a program that
knows nothing about orders needs no code for them. Threads of a halted program wait in the core and cost no time.

A program can have something that others wait for, such as a lock in shared memory. It counts such things in a number
beside the bits that it hears, and the core halts it when it lets go of the last one. A program that never does can
still be ended.

## Handles and rights

A program names an object by a number in its own table. The entry is one word with the object, its
rights, and the age of the place. The age is part of the number, so an old number does not name what came
after it, until the place was used 256 times. A handle can be copied with fewer rights and copied to
another program in a message. Nothing else gives access to an object.

A loan stands between a handle and an object. Whoever lent it can take it back, and then every copy names
nothing. Ordinary handles have nothing in between, so they pay nothing for it. Loans of loans go up to 8.

## Memory

- A region is a stretch of addresses with rights. It is private and filled at first use, or it shows a
  memory object that several programs can map.
- Every frame counts its users, so a private copy can wait until the first write.
- A processor keeps a few free frames of its own and asks the pool for more in groups.
- A processor remembers the tables of the last 8 programs. Each change that takes a page away raises
  the generation of the program, and a processor with an older one forgets what it knew.

- A program can keep memory for others, such as the bytes of a file. The core asks it for a page at a gate when
  somebody needs one that is not there, notes which pages change, and takes back those that did not change and that
  nobody used for a while. Its pages are paid from a purse that the keeper names.

## Limits

A purse counts frames, threads, objects, and time, and has a parent. A program pays from its purse, in
groups so that a page costs no walk up the tree. A purse that is empty refuses.

Objects count their users. Two programs that name each other would stay for good, so whoever made a purse
can take it back: every program that it paid for ends, also those of the purses in it. The core does this
in small steps between other work, like every end that can take long.

## Devices

A device belongs to one program. The core gives that program the registers of the device as memory, its
interrupts as notes, and an address space of its own behind the IOMMU. Without an IOMMU the core says so
at the start, and marks the program as one that can reach all memory.

## Guests

A guest is a whole machine with processors and memory of its own, for systems that need one. The core does
only what takes the rights of the core, with two kinds of objects. The first is the memory of a guest:
tables that the processor goes through after those of the guest, with no page in them that the program did
not have and pay for. The second is a processor of a guest. A thread of the program enters it with
`RunVirtual` and comes back when the guest needs something, at a date, or when somebody alerts it.

Both sides share a page with the registers of the guest (`virtual`). The core reads each number there once
and checks those that it loads by itself. What the processor may let the guest do is decided by the core
alone: every port, every model register but six, and every interrupt stops the guest.

What a stop means is the business of the program. The package `chips` has what most systems expect around
a processor: interrupt chips, clocks, model registers, and the instructions that reach for them. `host`
starts Linux with it.

Programs for Linux find `/dev/kvm`, where the processor can run guests. The part of SIX that lies in each such
program (`personality/source/machines.fn`) makes the machine from the same two kinds of objects and from
`chips`, so nothing about it runs with more rights than the program has, and the purse of the program pays. A
guest gets memory that the program shows with `MAP_SHARED`; what the program has for itself alone becomes
shared at the same address. Three things differ from Linux:

- A processor in a child after `fork` answers with an error, as on Linux, and so does the machine.
- The state of the vector registers cannot be read or set, so a guest cannot be saved and moved.
- The marks of written pages name exactly the pages that the guest wrote. Linux may name more.

Guests with Linux run on processors of Intel. For those of AMD only the tests of the core pass so far, in the emulator
of QEMU: a guest with Linux does not come to the end of its start there, and no real processor of AMD was tried.
