#!/bin/bash
# Dump runtime environment into /etc/environment so cron jobs inherit Docker env vars.
# Without this, cron spawns child processes with a minimal environment and
# MOTHERDUCK_TOKEN is invisible to scheduled jobs.
printenv | grep -v "^_=" >> /etc/environment
exec "$@"
