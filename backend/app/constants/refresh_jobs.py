from datetime import timedelta

# a job still running after this long is assumed to have crashed; the next run of
# the same job marks it failed so it does not stay the latest state forever
STALE_RUNNING_JOB_AFTER = timedelta(minutes=30)
