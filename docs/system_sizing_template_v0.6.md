# System Sizing Template v0.6

## Conclusion

Sizing must be based on concurrent users, record volumes, import batch size, Legal RAG corpus size, and reporting workload. The defaults below are pilot starting points, not final production guarantees.

## Inputs

| Metric | Pilot default | Client value |
|---|---:|---:|
| Named users | 25 | TBD |
| Concurrent users | 10 | TBD |
| Companies | 1 | TBD |
| Daily journal rows | 5,000 | TBD |
| Products | 50,000 | TBD |
| Partners | 25,000 | TBD |
| Stock moves per month | 100,000 | TBD |
| Legal documents | 10,000 | TBD |
| Attachments/filestore growth per month | 50 GB | TBD |

## Pilot baseline

| Component | Pilot baseline |
|---|---|
| CPU | 4 vCPU |
| RAM | 16 GB |
| PostgreSQL storage | NVMe SSD, 200 GB minimum |
| Filestore storage | 500 GB minimum |
| Backup storage | 3x active data size |
| Network | Private LAN/VPN only |

## Production notes

- Increase workers after load testing.
- Keep PostgreSQL and filestore on reliable persistent storage.
- Separate backups from primary storage.
- Legal RAG vector indexes may require separate storage if corpus grows significantly.
