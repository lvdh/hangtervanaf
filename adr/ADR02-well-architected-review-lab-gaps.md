# ADR02: Review the lab architecture against the Well-Architected pillars, and accept the lab gaps

- **Status:** Proposed
- **Date:** 2026-12-09
- **Deciders:** Laurens (course owner)
- **Related:** [ADR01](ADR01-tiered-scope-for-shortened-lab.md)

## Context

The original AWS Academy scenario asks for a solution "consistent with best practices of the AWS Well-Architected Framework". With the shortened lab (ADR01), the Well-Architected module may get little class time, and it is not a focus of this course.

The architecture students build is deliberately a lab, not production. It runs in a budget-limited AWS Academy account and is built in a few hours by students who are seeing several services for the first time. Some shortcuts are intentional. Without a record, those shortcuts look like oversights, or worse, like good practice.

Components in scope, as built after Tier 4 (Tier 5 adds the load test):

| Component | What it is in this lab |
|---|---|
| VPC and subnets | 1 VPC, 2 AZs, 1 public + 1 private subnet per AZ (VPC wizard) |
| Internet gateway (IGW) | Internet access for the public subnets |
| NAT gateway | 1 NAT gateway, in AZ A only |
| Bastion host | 1 EC2 instance in public subnet B. SSH from My IP. Runs the app until Tier 4. |
| Security groups | `bastion-sg`, `alb-sg`, `app-sg`, `db-sg`, chained by SG reference |
| ALB + target group | Internet-facing, HTTP 80 only, health check on `/healthz` |
| Launch template + ASG | Amazon Linux 2023, `t3.micro`, Standard CPU credits, min 2 / max 4, target tracking on request count per target |
| App | Read-only Python app. DB settings in user data and `/etc/studentapp.env`. Endpoints `/`, `/varz`, `/healthz`, `/burn` |
| RDS for PostgreSQL | Single AZ (AZ A), `db.t4g.micro`, not public, 1-day backups |
| Load test (Tier 5) | `ab` from the bastion, CloudWatch default metrics |

## Decision

We review the lab against the **six pillars** of the AWS Well-Architected Framework. For each pillar we record what the architecture already does well, and which gaps a production setup would close. We **accept** those gaps for this lab, for the reasons given. Students get a short reflection exercise (see the end of this record), so the framework comes up even when the module gets little time.

### 1. Operational excellence

| Component | Contribution |
|---|---|
| Launch template + user data | Repeatable, scripted server setup with no manual steps per instance |
| ASG + instance refresh | Changes roll out by replacing instances, not by editing them |
| App `/healthz`, `/varz` | Basic health and introspection endpoints |
| Tiered build, screenshots per tier | Small, verifiable steps, each with evidence |
| ADRs | Decisions are recorded |

| Gap | Production would | Accepted because |
|---|---|---|
| Built by hand in the console | Infrastructure as code (CloudFormation, CDK, Terraform), reviewed in pull requests | IaC is a separate learning goal and needs time we don't have |
| No central logging | App and system logs in CloudWatch Logs, with alarms | Out of scope. The app logs very little. |
| No runbooks or alarms | Alarms on 5xx, unhealthy hosts, CPU credits, plus runbooks | A lab has nobody on call |
| App downloaded from a Git tag at boot | Versioned artifacts or AMIs from a pipeline | Keeps the build simple and transparent |

### 2. Security

| Component | Contribution |
|---|---|
| Public and private subnets | The database is never reachable from the internet |
| Offline private subnets (Tiers 1 to 3) | No route out at all, so nothing can leak out from them |
| Security groups chained by reference | Least privilege between tiers: ALB to app, app and bastion to DB |
| Bastion with SSH from My IP only | A single, narrow admin entry point |
| RDS not public, own `db-sg` | Data layer isolated |
| Tier 4: web servers without public IPs, bastion stops serving HTTP | Attack surface reduced to the ALB and SSH on the bastion |
| IMDSv2 (AL2023 default) | Protects instance metadata against SSRF-style abuse |
| RDS encrypts the connection (SSL) | Database traffic encrypted in transit |

| Gap | Production would | Accepted because |
|---|---|---|
| DB password in user data and in clear text in `/etc/studentapp.env` | Secrets Manager or Parameter Store (SecureString), read through an IAM role, with rotation | Outside the course scope, costs time. The handout flags it as "not in production". |
| One master DB user (`postgres`) for the app | Separate least-privilege app user, read-only where possible | Keeps the setup short |
| HTTP only, no HTTPS | ACM certificate, HTTPS listener, HTTP redirected to HTTPS | No custom domain in the lab account |
| SSH with a shared lab key (`vockey`) | Session Manager (no open port 22, no keys) or per-user keys | SSH and bastions are core course content |
| No WAF, no authentication on the site | AWS WAF on the ALB, an authenticated app | POC scope, as in the original assignment |
| RDS storage encryption not explicitly required | Encryption at rest with KMS, enforced | Default settings are acceptable for the lab |
| No audit or threat detection | CloudTrail, GuardDuty, Config rules | Account-level services, managed by AWS Academy |

### 3. Reliability

| Component | Contribution |
|---|---|
| 2 AZs, ALB across both public subnets | Survives losing one web server or one AZ, on the web tier |
| ASG min 2 with ELB health checks | Failed instances are replaced automatically (failover test in Tier 2) |
| Shallow `/healthz` | A database problem doesn't make the ASG replace every instance |
| Instance refresh with 50% minimum healthy | Changes roll out without downtime |
| RDS automated backups (1 day) | Point-in-time restore within a day |

| Gap | Production would | Accepted because |
|---|---|---|
| RDS single AZ | Multi-AZ deployment, or Aurora with replicas | Doubles the database cost. A single AZ is enough for this course. |
| One NAT gateway, in AZ A | One NAT gateway per AZ, each private route table using its own AZ's | Cost. It's a good discussion point (Tier 4 question). |
| Bastion is a single instance | Session Manager, or a bastion in an ASG of 1 | Admin access only, no user impact |
| Backups kept 1 day, never tested | Longer retention, restore tests, cross-Region copies | Lab data is disposable |
| User data downloads from GitHub and PyPI at boot | Baked AMIs, or a private package mirror | Boot depends on external services, which is acceptable in a lab |

### 4. Performance efficiency

| Component | Contribution |
|---|---|
| ASG with target tracking on ALB request count per target | Capacity follows demand |
| ALB | Spreads requests evenly over healthy targets |
| App: one worker per vCPU | Uses all CPU of the instance |
| Load test + CloudWatch (Tier 5) | Measuring instead of guessing |

| Gap | Production would | Accepted because |
|---|---|---|
| `t3.micro` with Standard credits | An instance type sized from load tests; Unlimited mode or non-burstable types for steady load | Credits are a teaching point (Tier 5) |
| New connection to the database per request | Connection pooling (RDS Proxy, or pooling in the app) | The app is a demo. The load test uses `/burn`, which doesn't touch the DB. |
| No caching or CDN | CloudFront, ElastiCache | Not needed for the scenario's scale in a lab |
| Scaling metric chosen to make the lab work | Metric chosen from production behaviour, with tested scale-in and scale-out | The CPU credit behaviour makes CPU a poor metric here (see Tier 5) |

### 5. Cost optimization

| Component | Contribution |
|---|---|
| Small instance types, single-AZ RDS | Low baseline cost |
| No NAT gateway until Tier 4 | The most expensive hourly item only when needed |
| ASG min 2 / max 4 | Capacity is limited, so a load test can't run away |
| Standard CPU credits | No surprise charges for surplus credits |
| "Saving budget" section in the handout | ASG to 0, stop RDS and the bastion, cleanup order |

| Gap | Production would | Accepted because |
|---|---|---|
| No cost estimate or budget alerts | Pricing Calculator estimate, AWS Budgets alerts, cost allocation tags | The estimate was dropped (ADR01). AWS Academy shows the budget. |
| On-demand pricing only | Savings Plans or Reserved Instances for the baseline, Spot for burst capacity | No long-running workload |
| ALB, NAT and public IPv4 bill while idle | Right-sized, scheduled, or shared infrastructure | Students must clean up after the last tier |

### 6. Sustainability

| Component | Contribution |
|---|---|
| Scale-in after load | No idle capacity once demand drops |
| Small, burstable instances | Fits a mostly idle workload |
| Cleanup and "ASG to 0" between sessions | No resources running unused |

| Gap | Production would | Accepted because |
|---|---|---|
| x86 `t3` instances | Graviton (`t4g`) for better performance per watt | `t3` matches the course material. `t4g` is a small change, worth an optional mention. |
| Minimum of 2 instances, even at night | Scheduled scaling to match real usage | Lab sessions are short |
| Region chosen by the lab (`us-east-1`) | Region chosen with the carbon intensity of its grid in mind | Fixed by AWS Academy |

## Consequences

**Positive**

- Shortcuts are explicit. Students and reviewers can see what is lab-only and why.
- Every component is linked to at least one pillar. That supports a short Well-Architected discussion even without the full module.
- The gap tables double as a list of optional extensions.

**Negative / risks**

- Students might copy lab shortcuts into later work. The handout and this ADR label them clearly as "not production".
- This review isn't a formal Well-Architected Tool review. It doesn't use the AWS question set.
- If the lab changes (for example Secrets Manager comes back), write a new ADR that supersedes the relevant parts of this one.

## Reflection exercise for students (about 10 minutes)

Answer in a few sentences each. These questions are also in the README, at the end of Tier 4 (checklist item T4-8).

1. **Security:** Name two places where your architecture stops traffic it doesn't need, and the AWS feature that does it. Where is the database password stored, and what would you use in production?
2. **Reliability:** AZ A fails. Walk through what keeps working and what stops (web servers, NAT gateway, RDS). What two changes would fix it, and roughly what would they cost?
3. **Performance efficiency:** Why does the Auto Scaling group scale on request count per target instead of CPU in this lab?
4. **Cost optimization:** Which three resources cost money even when nobody uses the website? What did you do between sessions to save budget?
5. **Operational excellence:** You built everything by clicking in the console. What would change if you had to rebuild it for 20 classmates tomorrow?
6. **Sustainability:** Name one change that would make this architecture use less energy for the same work.
