// SPDX-License-Identifier: MPL-2.0
// A counter in a set that tells only what is new (EPOLLET). Every addition is new, whatever the counter held before.
#include <stdint.h>
#include <stdio.h>
#include <sys/epoll.h>
#include <sys/eventfd.h>
#include <unistd.h>

static int counter, set;

static void add(int times)
{
	uint64_t one = 1;

	while (times--)
		if (write(counter, &one, sizeof one) != sizeof one)
			puts("no addition");
}

static int news(void)
{
	struct epoll_event event;

	return epoll_wait(set, &event, 1, 0);
}

static long held(void)
{
	uint64_t value = 0;

	return read(counter, &value, sizeof value) == sizeof value ? (long)value : -1;
}

int main(void)
{
	struct epoll_event event = {.events = EPOLLIN | EPOLLET};

	counter = eventfd(0, EFD_NONBLOCK);
	set = epoll_create1(0);
	epoll_ctl(set, EPOLL_CTL_ADD, counter, &event);
	printf("nothing: %d\n", news());
	for (int before = 1; before <= 4; before++)
		for (int after = 1; after <= 4; after++) {
			add(before);
			int first = news(), again = news();
			long took = held();
			int emptied = news();
			add(after);
			printf("%d then %d: %d %d, held %ld, %d, %d\n", before, after, first, again, took, emptied, news());
			held();
		}
	add(1);
	printf("told: %d\n", news());
	add(1);
	printf("told without reading: %d %d\n", news(), news());
	return 0;
}
