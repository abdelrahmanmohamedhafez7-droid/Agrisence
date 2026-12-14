# SC01 controls rerun after deployment check

At executable candidate 746dea11b04f205ecf9b19954c90df2769c670ba / tree
701ce4845a308fd773879107deb7ec2c18ea0311, the four device-side SC01 wrapper controls
and strict historical G7p_1 were rerun because their consuming gateway source changed.
Actual receipt: `junit-sc01-after-deployment-change.xml`, 5 passed, no skips. This is
focused connected evidence only, not full regression or SC01 closure. The child commit
containing this evidence does not alter executable source or tests.
