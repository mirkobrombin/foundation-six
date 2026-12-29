# Design of the core

This page describes the core as it is meant to be. The parts that exist are marked with *done*.

## The way in and out (*done*)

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

Locks are taken in this order: program, door, waiting place, queue of a processor, pool of frames.

## Doors

A door is the only object that threads wait at for other programs. It takes calls, which wait for an
answer, and notes, which are bits that add up and never wait. Interrupts and timers send notes, so one
listener can wait for everything. The mark on a handle tells the listener who calls (*calls are done*).

When a program ends, everybody who waits for it goes on with an error (*done*).

## Handles and rights

A program names an object by a number in its own table. The entry has the object, a mark, and rights. A
handle can be copied with fewer rights and moved to another program in a message. Nothing else gives
access to an object.

## Memory

- A region is a stretch of addresses with rights. It is private and filled at first use, or it shows a
  memory object that several programs can map.
- Every frame counts its users, so a private copy can wait until the first write.
- A processor keeps a few free frames of its own and asks the pool for more in groups.
- A processor remembers the tables of the last 8 programs. Each change that takes a page away raises
  the generation of the program, and a processor with an older one forgets what it knew.

## Limits

A purse counts frames, threads, objects, and time, and has a parent. A program pays from its purse, in
groups so that a page costs no walk up the tree. A purse that is empty refuses.

## Devices

A device belongs to one program. The core gives it the registers of the device as memory, its
interrupts as notes, and an address space of its own behind the IOMMU. Without an IOMMU the core says so
at the start, and marks the program as one that can reach all memory.
