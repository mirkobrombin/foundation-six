echo "one process: $$"
ls /
cat /etc/words | sort | tr a-z A-Z
for i in 1 2 3; do echo "loop $i"; done
x=$(echo inner; echo two | wc -l); echo "caught: $x"
(exit 7); echo "status $?"
cd /etc && pwd && ls -l words
uname -a
/bin/nothing; echo "missing gives $?"
seq 1 20000 | sha256sum
yes | head -n 3
sleep 0.05 & wait; echo "waited"
trap "echo caught a signal" USR1; kill -USR1 $$; echo "after"
(sleep 5; echo never) & kill $!; wait $!; echo "killed gives $?"
sh -c "kill -9 \$\$"; echo "nine gives $?"
echo end
