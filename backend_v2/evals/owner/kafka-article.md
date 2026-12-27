# From cron to Kafka: what I learned

## Why we moved

Orders were processed by a job that ran every night. A customer who ordered at 9 in the morning saw no update until the next day.

## What went wrong first

Our first consumers processed messages for the same order out of sequence after a restart. We fixed it by using the order ID as the partition key and recording the last sequence number handled. That fix later became the MOTH library.

## What I would tell another team

Make every consumer safe to run twice. Put a dead-letter queue in before you need it. Watch consumer lag from the first day, not after the first outage.
