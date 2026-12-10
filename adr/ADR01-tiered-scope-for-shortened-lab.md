# ADR01: Tiered, reduced scope for the shortened web application lab

- **Status:** Accepted
- **Date:** 2026-12-09
- **Deciders:** Laurens (course owner)

## Context

CPL-AWS-11 was based on the AWS Academy lab project "Building a Highly Available, Scalable Web Application" (Cloud Web Application Builder). That project had four phases:

1. Architecture diagram and cost estimate
2. A monolithic app with its database on one EC2 instance
3. The database moved to RDS with a data migration, plus Cloud9 and Secrets Manager
4. ALB and Auto Scaling, and a load test from Cloud9

It took about 9 hours of class time, often more.

What changed:

- **Less time.** The semester is one week shorter and a new midterm took 3 hours. Officially 3 hours are left. The aim is to recover 4.5 to 6 hours by compressing other modules.
- **Cloud9 is gone.** It has been closed to new customers since 25 July 2024. CloudShell is blocked in the lab account.
- **The target architecture.** The course works towards a VPC with an IGW over 2 AZs, with a public and a private subnet in each. The public subnets hold an ALB, a NAT gateway (AZ A) and a bastion host (AZ B). The private subnets hold one web server per AZ and RDS in a single AZ. Cost estimates, Secrets Manager and load testing are outside the course scope.
- **Students.** They work individually and won't do homework. They respond best to a visible result: a web page, not a CLI prompt.

## Decision

Rebuild the lab as **five tiers**, each ending with a working, visible result. Students can stop after any tier and still have something that works.

| Tier | Content | Estimate |
|---|---|---|
| 1 Core | VPC wizard, bastion host running the app | ~40 min |
| 2 Web | Start RDS, launch template, ALB, Auto Scaling group with public web servers | ~2 h |
| 3 Data | RDS in offline subnets, load `students.sql`, instance refresh | ~50 min |
| 4 NAT | NAT gateway, Auto Scaling group moved to private subnets (target architecture), Well-Architected reflection | ~1 h 15 |
| 5 Load test (optional, can be done at home) | `ab` from the bastion, scaling, CPU credits | ~1 to 1.5 h |

Supporting choices:

- A ready-made, read-only Python app and user data scripts, provided in the repo.
- Amazon Linux 2023 for all instances.
- The VPC wizard for networking.
- RDS creation starts early in Tier 2 and runs in the background while students build the web tier. It costs nothing during Tier 1 and is first used in Tier 3.
- Hand-in is screenshots plus the ALB URL, with a checklist per tier.

**Totals:** Tiers 1 to 3 take about 3 h 30 min, and in 3 hours most students finish Tier 2. Tiers 1 to 4 take about 4 h 45 min. The full path is about 5 h 45 to 6 h 15, against about 9 h for the original.

## Alternatives considered

- **Keep the original and run it faster.** Rejected: 9 hours of content doesn't fit into 3 to 6, and Cloud9 can't be used any more.
- **Cut the original phases in proportion.** Rejected: students would stop in the middle of a phase without a working result, and the target architecture (NAT, private web servers) would never be reached.
- **Replace Cloud9 with CloudShell.** Rejected: blocked in the lab account, and CloudShell can't reach private subnets anyway. The bastion host fits the target architecture instead.
- **Keep Secrets Manager.** Rejected: out of scope for this course and costs time. The password lives in user data and `/etc/studentapp.env`, with a "not in production" note in the handout.
- **Students draw their own diagrams.** Rejected because of time. Diagrams are provided per tier.

## Consequences

**Positive**

- Every tier ends with a visible result: a web page on the bastion, then on the ALB, then student records, then "Public IP: none".
- Tier 4 matches the target architecture.
- Less debugging of code and installs. The concepts kept (multi-AZ, ALB, ASG, private RDS, bastion, NAT) go slightly further on networking than the original.

**Negative / risks**

- Dropped topics: the cost estimate, data migration, Secrets Manager and Cloud9-based workflows.
- The database password is in clear text in user data and on the instances.
- Tiers 1 to 3 run over 3 hours, so with only 3 hours, Tier 3 is a stretch.
- All times are estimates. They have not been timed in a dry run, so the first class run is the real test.
- The provided app and scripts are now course material that needs maintaining, for example AMI or package changes.
