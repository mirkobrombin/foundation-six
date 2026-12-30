// SPDX-License-Identifier: GPL-2.0
#include <errno.h>
#include <fcntl.h>
#include <stdint.h>
#include <unistd.h>
#include <linux/futex.h>
#include <sys/eventfd.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <sys/syscall.h>

#include "six.h"

#define SIX_SET_BELL	0x5301

int six_open(void **desk)
{
	int fd = open("/dev/six", O_RDWR | O_CLOEXEC);

	if (fd < 0)
		return -errno;
	*desk = mmap(NULL, SIX_PAGES * 4096, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0);
	if (*desk == MAP_FAILED) {
		int err = -errno;

		close(fd);
		return err;
	}
	return fd;
}

/* The counter that the other side adds to when there is work. */
int six_bell(int desk)
{
	int fd = eventfd(0, EFD_NONBLOCK | EFD_CLOEXEC);

	if (fd < 0)
		return -errno;
	if (ioctl(desk, SIX_SET_BELL, fd) < 0) {
		int err = -errno;

		close(fd);
		return err;
	}
	return fd;
}

void six_quiet(int bell)
{
	uint64_t count;

	while (read(bell, &count, sizeof(count)) == sizeof(count))
		;
}

void six_wake(unsigned int *number)
{
	int saved = errno;

	syscall(SYS_futex, number, FUTEX_WAKE, 8, NULL, NULL, 0);
	errno = saved;
}
