# CPL-AWS-11: Building a Highly Available Web Application

*Challenge lab project. Loosely based on the AWS Academy lab project "Building a Highly Available, Scalable Web Application".*

## Meet the customer: Hangtervanaf University

*Motto: **Hangt ervan af.** ("It depends.")*

Hangtervanaf University (`hangtervanaf.example`) is the proud home of the most honest answer in IT. Ask the registrar when the semester starts: it depends. Ask how much tuition costs: it depends on your Region, your instance type, and your data transfer. Ask when you graduate: eventually. Graduation is eventually consistent.

The university is known for its **Faculty of Trade-offs**, its **School of Well, Actually**, and its research-heavy **Department of Works On My Machine**. The official school colours are yellow, turquoise, red, and grey: the same as the arrows in your diagrams. That is not a coincidence. Nothing at Hangtervanaf is a coincidence, except the timetable. Its unofficial motto, *"Where every answer starts with a question"*, is printed on every hoodie, next to the IT helpdesk's favourite line: *"Have you tried turning your degree off and on again?"*

Every year, the admissions office has the same problem. When applications open, the student records website slows down or falls over, and the answer to "is it up?" is, of course, "it depends." The board would like that to be the only question on campus with a clear answer: **yes**.

**Exam policy at Hangtervanaf:** answering "It depends" earns 0 points. Answering "It depends, because…" with a good reason can earn full marks. The same goes for this project.

## Overview

Hangtervanaf University's admissions web application is slow or unavailable at peak times. As a cloud engineer, you build a proof of concept in AWS that is **highly available, load balanced, scalable, and secure**, with a database that can't be reached from the internet.

You build it with short hints, not step-by-step instructions. You've done each part in earlier labs.

The project has **five tiers**. Finish them in order. After each tier you have something that works.

| Tier | What you build | Time |
|---|---|---|
| **Tier 1: Core** | VPC, bastion host (with a first web page) | about 40 min |
| **Tier 2: Web** | Start the database, launch template, load balancer, Auto Scaling group with public web servers | about 2 h |
| **Tier 3: Data** | Connect the database, load student records, show them on the website | about 50 min |
| **Tier 4: NAT** | NAT gateway, then the web servers move to private subnets. | about 1 h 15 |
| **Tier 5: Load test** (optional, may be done at home) | Load test, scaling, and CPU credits | about 1 to 1.5 h |

You work **individually**. You hand in **screenshots and your load balancer URL** for each tier you finish (see the checklist at the end of each tier).

## Before you start

- **Region:** `us-east-1` (N. Virginia).
- **Key pair:** use the existing key pair **`vockey`**. Download the `.pem` file from the lab page (*AWS Details*) and keep it on your laptop.
- **AMI:** **Amazon Linux 2023 (kernel-6.18)** for all instances, the default AMI in the launch wizard. The SSH user is **`ec2-user`**.
- **Instance type:** `t3.micro` for all instances.
- **Budget:** you have 100 USD. The load balancer and public IPv4 addresses cost money every hour, also when you're not working. The NAT gateway (Tier 4) costs the most. See [Saving budget](#saving-budget-between-sessions).
- **Restrictions:** CloudShell and Cloud9 are not available. You work from your own laptop and through the bastion host.
- **Diagrams:** each tier starts with a small overview diagram. Colours: HTTP yellow, database turquoise, SSH red, management traffic (psql and SSH) dashed, outbound internet grey. The detailed diagrams are in `diagrams/`.
- **Files in this repository:**

| File | What it is |
|---|---|
| `diagrams/tier1-core.png` … `tier5-loadtest.png` | The architecture after each tier, as images. They are also shown in this README. |
| `diagrams/tier1-core.drawio` … `tier5-loadtest.drawio` | The same diagrams as editable source. Open them in [draw.io](https://app.diagrams.net). |
| `sql/students.sql` | Sample student records, loaded in Tier 3 |
| `userdata/bastion.sh` | User data for the bastion host. Installs `psql` and `ab`, and runs the app until Tier 4. |
| `userdata/launch-template.sh` | User data for the web servers. You fill in your database settings. |
| `app/app.py` | The web application. The launch template downloads it, so you don't need to change it. |

### The application

A small, read-only Python web application. It runs on port 80.

| Page | Shows |
|---|---|
| `/` | The **student records** (once loaded), which server answered (instance ID, **Name tag**, AZ, private and public IP), and whether it can reach the database. It also runs a query on `information_schema`. |
| `/varz` | Instance metadata, all instance tags, system and app parameters, and the database settings (password hidden). Add `?format=json` for JSON. |
| `/healthz` | `200` while the app runs. **Use this for the load balancer health check.** |
| `/healthz?db=1` | Also checks the database: `200` if reachable, `503` if not. |
| `/burn?ms=200` | Uses about 200 ms of CPU time per request (max 2000), to create load in Tier 5. |

The app reads its database settings from `/etc/studentapp.env` on every request. If a setting is wrong, you can fix it on a running server through the bastion host (`sudo nano /etc/studentapp.env`), without a restart.

> **Security note:** in this POC the database password is in the user data and in a file on the server. In production you would use a secrets service instead. That's out of scope here.

---

## Tier 1: Core (about 40 minutes)

Build the network and your way in: the campus gets a fence, a gate, and a porter's lodge. Diagram: [`diagrams/tier1-core.drawio`](diagrams/tier1-core.drawio) (editable in [draw.io](https://app.diagrams.net)).

![Tier 1 architecture](diagrams/tier1-core.png)

<details>
<summary>Overview diagram (Mermaid): Tier 1</summary>

```mermaid
flowchart LR
  users([Users])
  admin([Admin])
  internet((Internet))
  subgraph VPC
    subgraph Public
      bastion[Bastion host + app]
    end
    subgraph Private[Private, offline]
      prvempty[empty]
    end
  end
  admin <-- SSH 22 --> bastion
  users <-- HTTP 80 --> bastion
  bastion <-- outbound --> internet
  linkStyle 0 stroke:#DD3522,stroke-width:2px,stroke-dasharray:5 5
  linkStyle 1 stroke:#E6B800,stroke-width:2px
  linkStyle 2 stroke:#808080,stroke-width:2px
```

</details>

<details>
<summary>Subnet view (Mermaid): what runs where after Tier 1</summary>

```mermaid
flowchart TB
  subgraph VPC["VPC 10.0.0.0/16 + internet gateway"]
    direction LR
    subgraph azA["Availability Zone A"]
      direction TB
      subgraph pubA["Public subnet A"]
        direction TB
        pubAe[empty]
      end
      subgraph prvA["Private subnet A, offline"]
        direction TB
        prvAe[empty]
      end
      pubA ~~~ prvA
    end
    subgraph azB["Availability Zone B"]
      direction TB
      subgraph pubB["Public subnet B"]
        direction TB
        bastion[Bastion host + app]
      end
      subgraph prvB["Private subnet B, offline"]
        direction TB
        prvBe[empty]
      end
      pubB ~~~ prvB
    end
    azA ~~~ azB
  end
  classDef res fill:#ffffff,stroke:#232F3E,color:#232F3E
  classDef empty fill:none,stroke:none,color:#999999
  class pubAe empty
  class prvAe empty
  class bastion res
  class prvBe empty
  style pubA fill:#F2F6E8,stroke:#7AA116
  style pubB fill:#F2F6E8,stroke:#7AA116
  style prvA fill:#E6F6F7,stroke:#00A4A6
  style prvB fill:#E6F6F7,stroke:#00A4A6
  style azA fill:none,stroke:#147EBA,stroke-dasharray:5 5
  style azB fill:none,stroke:#147EBA,stroke-dasharray:5 5
  style VPC fill:none,stroke:#8C4FFF
```

</details>

### 1.1 Create the VPC (15 min)

Use **Create VPC > VPC and more**:

- Name tag auto-generation: `lab`. IPv4 CIDR: `10.0.0.0/16`
- **2** Availability Zones, **2** public subnets, **2** private subnets
- **NAT gateways: None.** **VPC endpoints: None.**
- DNS hostnames and DNS resolution: **enabled**

Then edit **both public subnets**: turn on **Auto-assign public IPv4 address**.

**Check:** open the VPC's **Resource map**. The public subnets route to the internet gateway. The private subnets have **no route out at all**: they are **offline**.

### 1.2 Create the bastion security group (5 min)

Create `bastion-sg` in your VPC with two inbound rules:

- **SSH 22 from My IP**
- **HTTP 80 from My IP**. This one is temporary: the bastion runs the web app until Tier 4, so you can see a web page from the start.

You create the other security groups in the tier that needs them. Wherever possible, use another **security group** as the source, not an IP range.

### 1.3 Launch the bastion host (20 min)

Launch an instance: name `bastion`, Amazon Linux 2023, `t3.micro`, key pair `vockey`, **public subnet in AZ B**, public IP enabled, security group `bastion-sg`. Under *Advanced details*: **Allow tags in metadata: Enable**, and user data `userdata/bastion.sh`.

**Your first web page:** after 2 to 3 minutes, open `http://<bastion-public-IP>/` (**http**, not https). You should see the app with **Name tag: bastion**, your AZ, and a yellow **Database not configured yet**. Look around on `/varz` too.

Connect from your laptop:

```bash
ssh -i labsuser.pem ec2-user@<bastion-public-IP>
```

Then make connecting easier. Create the file `~/.ssh/config` on your laptop (on Windows: `C:\Users\<you>\.ssh\config`, without an extension). Use the path to your own `.pem` file:

```
Host bastion
    HostName <bastion-public-IP>
    User ec2-user
    IdentityFile ~/Downloads/labsuser.pem

Host 10.0.*
    User ec2-user
    IdentityFile ~/Downloads/labsuser.pem
    ProxyJump bastion
```

Now `ssh bastion` connects to the bastion. In Tier 2, `ssh <private-IP>` jumps through the bastion to a web server. Your key stays on your laptop: never copy it to the bastion.

On the bastion, check that the tools are installed: `psql --version` and `ab -V`.

### Tier 1 checklist: hand in

- [ ] **T1-1** VPC **Resource map**: subnets, route tables, internet gateway
- [ ] **T1-2** Inbound rules of `bastion-sg`
- [ ] **T1-3** Your browser: the app on `http://<bastion-public-IP>/` with **Name tag: bastion**
- [ ] **T1-4** Your terminal: `ssh bastion` working, with the output of `psql --version`

---

## Tier 2: Web (about 2 hours)

Public web servers in an Auto Scaling group, behind a load balancer. The database starts creating in the background, but you don't connect it yet. Does the website work without one? It depends, and here the answer is yes. Diagram: [`diagrams/tier2-web.drawio`](diagrams/tier2-web.drawio) (editable in [draw.io](https://app.diagrams.net)).

![Tier 2 architecture](diagrams/tier2-web.png)

<details>
<summary>Overview diagram (Mermaid): Tier 2</summary>

```mermaid
flowchart LR
  users([Users])
  admin([Admin])
  internet((Internet))
  subgraph VPC
    subgraph Public
      alb{{Load balancer}}
      web[Web servers<br>Auto Scaling group]
      bastion[Bastion host + app]
    end
    subgraph Private[Private, offline]
      rds[(RDS - creating)]
    end
  end
  users <-- HTTP 80 --> alb
  alb <-- HTTP 80 --> web
  admin <-- SSH 22 --> bastion
  users <-- HTTP 80 --> bastion
  bastion <-- SSH 22 --> web
  web <-- outbound --> internet
  linkStyle 0 stroke:#E6B800,stroke-width:2px
  linkStyle 1 stroke:#E6B800,stroke-width:2px
  linkStyle 2 stroke:#DD3522,stroke-width:2px,stroke-dasharray:5 5
  linkStyle 3 stroke:#E6B800,stroke-width:2px
  linkStyle 4 stroke:#DD3522,stroke-width:2px,stroke-dasharray:5 5
  linkStyle 5 stroke:#808080,stroke-width:2px
```

</details>

<details>
<summary>Subnet view (Mermaid): what runs where after Tier 2</summary>

```mermaid
flowchart TB
  subgraph VPC["VPC 10.0.0.0/16 + internet gateway"]
    direction LR
    subgraph azA["Availability Zone A"]
      direction TB
      subgraph pubA["Public subnet A"]
        direction TB
        albA[Load balancer node]
        webA[Web server]
        albA ~~~ webA
      end
      subgraph prvA["Private subnet A, offline"]
        direction TB
        rds[(RDS - creating)]
      end
      pubA ~~~ prvA
    end
    subgraph azB["Availability Zone B"]
      direction TB
      subgraph pubB["Public subnet B"]
        direction TB
        albB[Load balancer node]
        bastion[Bastion host + app]
        webB[Web server]
        albB ~~~ bastion ~~~ webB
      end
      subgraph prvB["Private subnet B, offline"]
        direction TB
        prvBe[empty]
      end
      pubB ~~~ prvB
    end
    azA ~~~ azB
  end
  classDef res fill:#ffffff,stroke:#232F3E,color:#232F3E
  classDef empty fill:none,stroke:none,color:#999999
  class albA res
  class webA res
  class rds res
  class albB res
  class bastion res
  class webB res
  class prvBe empty
  style pubA fill:#F2F6E8,stroke:#7AA116
  style pubB fill:#F2F6E8,stroke:#7AA116
  style prvA fill:#E6F6F7,stroke:#00A4A6
  style prvB fill:#E6F6F7,stroke:#00A4A6
  style azA fill:none,stroke:#147EBA,stroke-dasharray:5 5
  style azB fill:none,stroke:#147EBA,stroke-dasharray:5 5
  style VPC fill:none,stroke:#8C4FFF
```

</details>

### 2.1 Create the web and database security groups (10 min)

| Security group | Inbound |
|---|---|
| `alb-sg` | HTTP 80 from `0.0.0.0/0` |
| `app-sg` | HTTP 80 from `alb-sg`; SSH 22 from `bastion-sg` |
| `db-sg` | PostgreSQL 5432 from `bastion-sg` and from `app-sg` |

### 2.2 Start creating the database (15 min, then let it create)

The database takes 10 to 20 minutes to create. Start it now and let it create while you build the rest of Tier 2. You connect to it in Tier 3.

1. Create a **DB subnet group** `lab-db-subnets` with the two **private** subnets.
2. Create an **RDS for PostgreSQL** database (Full configuration):
   - Template **Free tier**, or **Dev/Test** with **Single-AZ**. Default engine version.
   - Identifier `lab-db`, master username `postgres`, **self-managed** password. Write it down. Don't use `/ " @ '` or spaces.
   - `db.t4g.micro` or `db.t3.micro`, 20 GB gp3, storage autoscaling **off**
   - VPC: your VPC, subnet group `lab-db-subnets`, **public access: No**, security group **`db-sg` only** (remove `default`), AZ `us-east-1a`
   - Enhanced Monitoring **off**. Under *Additional configuration*: **initial database name `studentdb`**, backups 1 day.


Don't wait for it: continue with 2.3. Your website doesn't need the database yet.

### 2.3 Create the launch template (25 min)

1. Open `userdata/launch-template.sh`. **Leave the database placeholders as they are**: you have no database yet. The website works anyway and shows a yellow **Database not configured yet**. You connect the database in Tier 3. Don't change `APP_URL`: your teacher has set it.
2. Create a **launch template** `app-lt`:
   - Amazon Linux 2023 (kernel-6.18), `t3.micro`, key pair `vockey`
   - Network settings: **don't include a subnet**. Security group **`app-sg`**. Under *Advanced network configuration*, set **Auto-assign public IP: Enable**.
   - Resource tags: **`Name` = `app-server`**, applied to **instances**
   - *Advanced details*:
     - **Credit specification: Standard** (you'll see why in Tier 5)
     - **Allow tags in metadata: Enable** (otherwise the app can't show the Name tag)
     - **User data:** your edited `launch-template.sh`

### 2.4 Create the target group and the load balancer (20 min)

1. **Target group** `app-tg`: type *Instances*, HTTP 80, your VPC. Health check path **`/healthz`**. Don't register any targets: the Auto Scaling group does that.
2. **Application Load Balancer** `lab-alb`: internet-facing, IPv4, your VPC, **both public subnets**, security group **`alb-sg` only**. Listener HTTP 80 → `app-tg`.

### 2.5 Create the Auto Scaling group (25 min)

Create an **Auto Scaling group** `app-asg`:

- Launch template `app-lt` (version *Latest*)
- Your VPC, **both public subnets**
- Attach to the existing load balancer target group **`app-tg`**. Turn on **Elastic Load Balancing health checks**.
- Desired **2**, minimum **2**, maximum **4**
- Scaling policy: **Target tracking**, metric **Application Load Balancer request count per target**, target group `app-tg`, target value **100**
- Instance warmup: 120 seconds

Wait until both targets in `app-tg` are **healthy**. This takes 3 to 5 minutes.

### 2.6 Test (25 min)

1. Open `http://<ALB-DNS-name>/` (**http**, not https). Check: the yellow **Database not configured yet**, and a **Name tag** is shown. Refresh a few times: the instance ID and AZ should alternate.
2. Open `/varz`. Find the instance type, the AMI ID, and the tags the Auto Scaling group added.
3. Open `/healthz`, then `/healthz?db=1`. Why does the second one return `503`, while the load balancer still sees the targets as healthy?
4. **SSH to a web server through the bastion:** `ssh <web-server-private-IP>` (see the SSH config from 1.3). On the web server, try: `systemctl status studentapp`, `curl -s localhost/healthz`, `sudo tail -n 20 /var/log/cloud-init-output.log`.
5. **Failover test:** terminate one web server instance. Does the site keep working? How long until the Auto Scaling group launches a replacement, and until it's healthy?

**Troubleshooting**

| Symptom | Check |
|---|---|
| Targets stay *unhealthy* | `app-sg` allows 80 from `alb-sg`; health check path `/healthz`; wait for the user data (see `cloud-init-output.log`) |
| User data failed at `dnf` or `curl` | The instance has no public IP (launch template, 2.3) or the subnet has no route to the internet gateway |
| Page shows yellow **Database not configured yet** | The settings still contain `<placeholders>`. Connect the database in Tier 3 (step 3.3). |
| Page shows **Cannot connect to the database** | `db-sg` allows 5432 from `app-sg`; endpoint and password in `/etc/studentapp.env` |
| Name tag "not available" | *Allow tags in metadata* in the launch template. Fix it in a new template version, then run an instance refresh. |

### Tier 2 checklist: hand in

Hand in your **load balancer URL** and:

- [ ] **T2-1** Inbound rules of `alb-sg`, `app-sg`, and `db-sg`
- [ ] **T2-2** Target group `app-tg` with **2 healthy** targets
- [ ] **T2-3** Auto Scaling group: details with the scaling policy, and the **Activity** tab after your failover test
- [ ] **T2-4** The app's home page through the load balancer URL, with the Name tag
- [ ] **T2-5** Your terminal: SSH through the bastion to a web server, with the output of `curl -s localhost/healthz`
- [ ] **T2-6** RDS databases list: `lab-db` *Creating* or *Available*

---

## Tier 3: Data (about 50 minutes)

Connect the database you started in 2.2, load student records, and watch them appear on your website. Admissions finally has something to admit. Diagram: [`diagrams/tier3-data.drawio`](diagrams/tier3-data.drawio) (editable in [draw.io](https://app.diagrams.net)).

![Tier 3 architecture](diagrams/tier3-data.png)

<details>
<summary>Overview diagram (Mermaid): Tier 3</summary>

```mermaid
flowchart LR
  users([Users])
  admin([Admin])
  internet((Internet))
  subgraph VPC
    subgraph Public
      alb{{Load balancer}}
      web[Web servers<br>Auto Scaling group]
      bastion[Bastion host + app]
    end
    subgraph Private[Private, offline]
      rds[(RDS<br>student records)]
    end
  end
  users <-- HTTP 80 --> alb
  alb <-- HTTP 80 --> web
  admin <-- SSH 22 --> bastion
  users <-- HTTP 80 --> bastion
  bastion <-- SSH 22 --> web
  web <-- outbound --> internet
  web <-- 5432 --> rds
  bastion <-. psql 5432 .-> rds
  linkStyle 0 stroke:#E6B800,stroke-width:2px
  linkStyle 1 stroke:#E6B800,stroke-width:2px
  linkStyle 2 stroke:#DD3522,stroke-width:2px,stroke-dasharray:5 5
  linkStyle 3 stroke:#E6B800,stroke-width:2px
  linkStyle 4 stroke:#DD3522,stroke-width:2px,stroke-dasharray:5 5
  linkStyle 5 stroke:#808080,stroke-width:2px
  linkStyle 6 stroke:#00A4A6,stroke-width:2px
  linkStyle 7 stroke:#00A4A6,stroke-width:2px,stroke-dasharray:5 5
```

</details>

<details>
<summary>Subnet view (Mermaid): what runs where after Tier 3</summary>

```mermaid
flowchart TB
  subgraph VPC["VPC 10.0.0.0/16 + internet gateway"]
    direction LR
    subgraph azA["Availability Zone A"]
      direction TB
      subgraph pubA["Public subnet A"]
        direction TB
        albA[Load balancer node]
        webA[Web server]
        albA ~~~ webA
      end
      subgraph prvA["Private subnet A, offline"]
        direction TB
        rds[(RDS<br>student records)]
      end
      pubA ~~~ prvA
    end
    subgraph azB["Availability Zone B"]
      direction TB
      subgraph pubB["Public subnet B"]
        direction TB
        albB[Load balancer node]
        bastion[Bastion host + app]
        webB[Web server]
        albB ~~~ bastion ~~~ webB
      end
      subgraph prvB["Private subnet B, offline"]
        direction TB
        prvBe[empty]
      end
      pubB ~~~ prvB
    end
    azA ~~~ azB
  end
  classDef res fill:#ffffff,stroke:#232F3E,color:#232F3E
  classDef empty fill:none,stroke:none,color:#999999
  class albA res
  class webA res
  class rds res
  class albB res
  class bastion res
  class webB res
  class prvBe empty
  style pubA fill:#F2F6E8,stroke:#7AA116
  style pubB fill:#F2F6E8,stroke:#7AA116
  style prvA fill:#E6F6F7,stroke:#00A4A6
  style prvB fill:#E6F6F7,stroke:#00A4A6
  style azA fill:none,stroke:#147EBA,stroke-dasharray:5 5
  style azB fill:none,stroke:#147EBA,stroke-dasharray:5 5
  style VPC fill:none,stroke:#8C4FFF
```

</details>

### 3.1 Check the database (5 min)

In the RDS console, `lab-db` must be *Available*. Still *Creating*? Wait a few minutes. Note the **endpoint** on the *Connectivity & security* tab.

On the bastion:

```bash
psql -h <RDS-endpoint> -U postgres -d studentdb -c "SELECT version();"
```

**`psql` hangs?** Check `db-sg` (5432 from `bastion-sg`) and the database status.

**Can anyone else reach it?** On your **laptop** (not the bastion), run `nslookup <RDS-endpoint>`. The answer is a private `10.0.x.x` address: the database only exists inside your VPC. Then look at the inbound rules of `db-sg` once more: only `bastion-sg` and `app-sg`, nothing else.

### 3.2 Connect the bastion's web page (10 min)

The bastion runs the app too. Give it the real database settings:

```bash
sudo nano /etc/studentapp.env     # set DB_HOST (endpoint, without :5432) and DB_PASSWORD
```

Save, then refresh `http://<bastion-public-IP>/`: the page turns green, **Connected**, and says **No student records yet**. No restart needed.

### 3.3 Load the student records (10 min)

The bastion's user data downloaded `students.sql` to your home folder. Load it:

```bash
psql -h <RDS-endpoint> -U postgres -d studentdb -f ~/students.sql
```

Refresh the bastion's page: you now see the student records, read from RDS.

### 3.4 Connect the web servers (25 min)

1. Edit your copy of `userdata/launch-template.sh`: fill in `DB_HOST` and `DB_PASSWORD`. Keep the single quotes.
2. Create a **new version** of `app-lt` with this user data. Set `app-asg` to use launch template version **Latest**.
3. Start an **instance refresh** on `app-asg` (*Instance refresh* tab, minimum healthy percentage 50%). The group replaces its instances one by one with instances from the new version, while the site stays up. Keep refreshing the load balancer URL while it runs: yellow pages turn into student records.
4. Check: the load balancer URL shows the **student records** on every instance. `/healthz?db=1` returns `"status": "ok"`.

**Question:** user data runs only at an instance's first boot. Why does that make the instance refresh necessary?

### Tier 3 checklist: hand in

- [ ] **T3-1** Your laptop's terminal: `nslookup <RDS-endpoint>` returning a private `10.0.x.x` address
- [ ] **T3-2** RDS **Connectivity & security**: public access *No*, `db-sg`, private subnets
- [ ] **T3-3** Your terminal: loading `students.sql` with `psql`
- [ ] **T3-4** Auto Scaling group **Instance refresh** tab showing it succeeded
- [ ] **T3-5** The load balancer URL showing the **student records**

---

## Tier 4: NAT (about 1 hour 15 minutes)

Diagram: [`diagrams/tier4-nat.drawio`](diagrams/tier4-nat.drawio) (editable in [draw.io](https://app.diagrams.net)). In this tier you move the web servers out of the internet's reach. This is how web tiers are usually built in production, so the answer to "do I need to know this?" does not depend on anything.

![Tier 4 architecture](diagrams/tier4-nat.png)

<details>
<summary>Overview diagram (Mermaid): Tier 4</summary>

```mermaid
flowchart LR
  users([Users])
  admin([Admin])
  internet((Internet))
  subgraph VPC
    subgraph Public
      alb{{Load balancer}}
      bastion[Bastion host]
      nat[NAT gateway]
    end
    subgraph Private
      web[Web servers<br>Auto Scaling group]
      rds[(RDS<br>student records)]
    end
  end
  users <-- HTTP 80 --> alb
  alb <-- HTTP 80 --> web
  admin <-- SSH 22 --> bastion
  bastion <-- SSH 22 --> web
  web <-- 5432 --> rds
  bastion <-. psql 5432 .-> rds
  web <-- outbound --> nat
  nat <-- outbound --> internet
  linkStyle 0 stroke:#E6B800,stroke-width:2px
  linkStyle 1 stroke:#E6B800,stroke-width:2px
  linkStyle 2 stroke:#DD3522,stroke-width:2px,stroke-dasharray:5 5
  linkStyle 3 stroke:#DD3522,stroke-width:2px,stroke-dasharray:5 5
  linkStyle 4 stroke:#00A4A6,stroke-width:2px
  linkStyle 5 stroke:#00A4A6,stroke-width:2px,stroke-dasharray:5 5
  linkStyle 6 stroke:#808080,stroke-width:2px
  linkStyle 7 stroke:#808080,stroke-width:2px
```

</details>

<details>
<summary>Subnet view (Mermaid): what runs where after Tier 4</summary>

```mermaid
flowchart TB
  subgraph VPC["VPC 10.0.0.0/16 + internet gateway"]
    direction LR
    subgraph azA["Availability Zone A"]
      direction TB
      subgraph pubA["Public subnet A"]
        direction TB
        albA[Load balancer node]
        nat[NAT gateway]
        albA ~~~ nat
      end
      subgraph prvA["Private subnet A"]
        direction TB
        webA[Web server]
        rds[(RDS<br>student records)]
        webA ~~~ rds
      end
      pubA ~~~ prvA
    end
    subgraph azB["Availability Zone B"]
      direction TB
      subgraph pubB["Public subnet B"]
        direction TB
        albB[Load balancer node]
        bastion[Bastion host]
        albB ~~~ bastion
      end
      subgraph prvB["Private subnet B"]
        direction TB
        webB[Web server]
      end
      pubB ~~~ prvB
    end
    azA ~~~ azB
  end
  classDef res fill:#ffffff,stroke:#232F3E,color:#232F3E
  classDef empty fill:none,stroke:none,color:#999999
  class albA res
  class nat res
  class webA res
  class rds res
  class albB res
  class bastion res
  class webB res
  style pubA fill:#F2F6E8,stroke:#7AA116
  style pubB fill:#F2F6E8,stroke:#7AA116
  style prvA fill:#E6F6F7,stroke:#00A4A6
  style prvB fill:#E6F6F7,stroke:#00A4A6
  style azA fill:none,stroke:#147EBA,stroke-dasharray:5 5
  style azB fill:none,stroke:#147EBA,stroke-dasharray:5 5
  style VPC fill:none,stroke:#8C4FFF
```

</details>

### Step 1: Add the NAT gateway (20 min)

The private subnets are offline. Web servers in a private subnet still need to reach the internet **outbound**, to install packages and download the app.

1. Create a **NAT gateway** in the **public subnet in AZ A**: connectivity type *Public*, allocate an **Elastic IP**.
2. Edit the **route tables of both private subnets**: add `0.0.0.0/0` → your NAT gateway.

**Check:** the Resource map now shows the private subnets routing to the NAT gateway.

**Question:** your database is also in a private subnet. Can the internet now reach the database? Why not?

### Step 2: Move the Auto Scaling group to the private subnets (40 min)

1. Create a **new version** of `app-lt`: set **Auto-assign public IP** to **Disable**. Keep everything else.
2. Edit `app-asg`:
   - Launch template version: **Latest**
   - Network: select the **two private subnets** and remove the public subnets
3. Start an **instance refresh** on `app-asg` (minimum healthy percentage 50%). The group replaces the web servers one by one with new ones in the private subnets.
4. While it runs, keep refreshing the load balancer URL. Does the app stay available?
5. Test again: the home page shows the student records, the **Private IP** is now in a private subnet range, and **Public IP** says *none*. SSH through the bastion still works.

### Step 3: The bastion is not a web server (5 min)

Remove the inbound rule **HTTP 80 from My IP** from `bastion-sg`, and stop the app on the bastion:

```bash
sudo systemctl disable --now studentapp
```

Now the only way into your network is SSH to the bastion, and the only way to the website is the load balancer.

**Questions**

- The load balancer is in the public subnets, the web servers in the private subnets. How does a user's request reach a web server, and how does the answer get back?
- The NAT gateway and the database are both in AZ A. What happens to your application if AZ A fails? What would you change, and what would it cost?

### Reflection: Well-Architected (10 min)

The AWS Well-Architected Framework has six pillars. Answer in a few sentences each. Remember the exam policy: "it depends" alone earns nothing, "it depends, because…" earns the points. Your teacher's [ADR02](adr/ADR02-well-architected-review-lab-gaps.md) lists what this lab does well and which shortcuts it takes on purpose. Try to answer before you read it.

1. **Security:** Name two places where your architecture blocks traffic it doesn't need, and the AWS feature that does it. Where is the database password stored, and what would you use in production?
2. **Reliability:** AZ A fails. Walk through what keeps working and what stops (web servers, NAT gateway, RDS). What two changes would fix it, and roughly what would they cost?
3. **Performance efficiency:** Why does the Auto Scaling group scale on request count per target instead of CPU in this lab? (If you haven't done Tier 5 yet, give your best guess.)
4. **Cost optimization:** Which three resources cost money even when nobody uses the website? What did you do between sessions to save budget?
5. **Operational excellence:** You built everything by clicking in the console. What would change if you had to rebuild it for 20 classmates tomorrow?
6. **Sustainability:** Name one change that would make this architecture use less energy for the same work.

### Tier 4 checklist: hand in

- [ ] **T4-1** VPC **Resource map** with the NAT gateway
- [ ] **T4-2** Route table of a private subnet, with the route to the NAT gateway
- [ ] **T4-3** Auto Scaling group **Instance refresh** (or *Activity*) showing it succeeded
- [ ] **T4-4** EC2 instance list: web servers in the private subnets **without a public IPv4 address**
- [ ] **T4-5** The app's home page through the load balancer URL, with **Public IP: none**
- [ ] **T4-6** Inbound rules of `bastion-sg`: SSH only
- [ ] **T4-7** Your answers to the two questions above (a few sentences)
- [ ] **T4-8** Your answers to the six Well-Architected reflection questions

---

## Tier 5 (optional): Load test, scaling, and CPU credits (about 1 to 1.5 hours)

Diagram: [`diagrams/tier5-loadtest.drawio`](diagrams/tier5-loadtest.drawio) (editable in [draw.io](https://app.diagrams.net)).

Admissions day at Hangtervanaf: everyone applies at once. How many requests can your setup handle? It depends, and in this tier you find out on what.

![Tier 5 architecture](diagrams/tier5-loadtest.png)

<details>
<summary>Overview diagram (Mermaid): Tier 5</summary>

```mermaid
flowchart LR
  users([Users])
  admin([Admin])
  internet((Internet))
  cw[CloudWatch<br>metrics]
  subgraph VPC
    subgraph Public
      alb{{Load balancer}}
      bastion[Bastion host]
      nat[NAT gateway]
    end
    subgraph Private
      web[Web servers<br>Auto Scaling group]
      rds[(RDS<br>student records)]
    end
  end
  users <-- HTTP 80 --> alb
  alb <-- HTTP 80 --> web
  admin <-- SSH 22 --> bastion
  bastion <-- SSH 22 --> web
  web <-- 5432 --> rds
  bastion <-. psql 5432 .-> rds
  web <-- outbound --> nat
  nat <-- outbound --> internet
  bastion <-- ab load test --> alb
  web -. metrics .-> cw
  linkStyle 0 stroke:#E6B800,stroke-width:2px
  linkStyle 1 stroke:#E6B800,stroke-width:2px
  linkStyle 2 stroke:#DD3522,stroke-width:2px,stroke-dasharray:5 5
  linkStyle 3 stroke:#DD3522,stroke-width:2px,stroke-dasharray:5 5
  linkStyle 4 stroke:#00A4A6,stroke-width:2px
  linkStyle 5 stroke:#00A4A6,stroke-width:2px,stroke-dasharray:5 5
  linkStyle 6 stroke:#808080,stroke-width:2px
  linkStyle 7 stroke:#808080,stroke-width:2px
  linkStyle 8 stroke:#E6B800,stroke-width:2px
```

</details>

<details>
<summary>Subnet view (Mermaid): what runs where after Tier 5</summary>

```mermaid
flowchart TB
  subgraph VPC["VPC 10.0.0.0/16 + internet gateway"]
    direction LR
    subgraph azA["Availability Zone A"]
      direction TB
      subgraph pubA["Public subnet A"]
        direction TB
        albA[Load balancer node]
        nat[NAT gateway]
        albA ~~~ nat
      end
      subgraph prvA["Private subnet A"]
        direction TB
        webA[Web server]
        rds[(RDS<br>student records)]
        webA ~~~ rds
      end
      pubA ~~~ prvA
    end
    subgraph azB["Availability Zone B"]
      direction TB
      subgraph pubB["Public subnet B"]
        direction TB
        albB[Load balancer node]
        bastion[Bastion host<br>ab load test]
        albB ~~~ bastion
      end
      subgraph prvB["Private subnet B"]
        direction TB
        webB[Web server]
      end
      pubB ~~~ prvB
    end
  end
  cw[CloudWatch]
  VPC ~~~ cw
  classDef res fill:#ffffff,stroke:#232F3E,color:#232F3E
  classDef empty fill:none,stroke:none,color:#999999
  class albA res
  class nat res
  class webA res
  class rds res
  class albB res
  class bastion res
  class webB res
  style pubA fill:#F2F6E8,stroke:#7AA116
  style pubB fill:#F2F6E8,stroke:#7AA116
  style prvA fill:#E6F6F7,stroke:#00A4A6
  style prvB fill:#E6F6F7,stroke:#00A4A6
  style azA fill:none,stroke:#147EBA,stroke-dasharray:5 5
  style azB fill:none,stroke:#147EBA,stroke-dasharray:5 5
  style VPC fill:none,stroke:#8C4FFF
```

</details>

You can do this tier at home. Start the lab first, and update **`bastion-sg`**: your home IP is different from your campus IP.

### 5.1 Watch before you start (10 min)

Open these in separate browser tabs:

- **EC2 > Auto Scaling groups > `app-asg`:** *Activity* and *Monitoring*
- **EC2 > Target groups > `app-tg` > Monitoring:** *Request count* and *Target response time*
- **CloudWatch > Metrics > EC2 > Per-Instance Metrics:** for your web servers, graph **`CPUUtilization`** and **`CPUCreditBalance`** together

Write down each web server's current **CPU credit balance**.

### 5.2 Run the load test (30 min)

On the **bastion host**, send many requests to `/burn`:

```bash
# 20 requests at a time, each using 100 ms of CPU, for up to 20 minutes
ab -t 1200 -n 1000000 -c 20 -s 60 "http://<ALB-DNS-name>/burn?ms=100"
```

Let it run. Meanwhile, in a second SSH session or your browser:

- Open `http://<ALB-DNS-name>/burn?ms=100` a few times. Look at `wall_ms`: the time the request really took. Compare it to `cpu_ms`.
- Watch the Auto Scaling group: when does it **scale out**? How many instances does it add?
- Watch `CPUUtilization` and `CPUCreditBalance` per instance.

Stop `ab` with **Ctrl+C** when you've seen enough. Then watch the group **scale in** again (this takes about 15 minutes).

### 5.3 Understand what you saw (20 min)

Answer these:

1. Why does the scaling policy use **request count per target** and not CPU? *Hint:* look at the CPU of the newly launched instances.
2. A `t3.micro` in **Standard** credit mode earns 12 CPU credits per hour and has a baseline of 10% per vCPU. What happened to `CPUUtilization` when the credit balance reached 0? And what happened to `wall_ms` and the target response time?
3. The new instances started with a credit balance of **0**. Why, and what does that mean for instances that scale out at a peak?
4. What would change with credit mode **Unlimited**, and what would it cost?
5. How many requests per second did your setup handle (see the `ab` output)? What was the bottleneck?

> In the `ab` output, *Failed requests* counts responses with a different length. The JSON from `/burn` changes length all the time, so a high number there is normal. *Non-2xx responses* is what matters.

### Tier 5 checklist: hand in

- [ ] **T5-1** Auto Scaling group **Activity** tab showing scale-out and scale-in
- [ ] **T5-2** CloudWatch graph of `CPUUtilization` and `CPUCreditBalance` for at least two instances, one original and one scaled out
- [ ] **T5-3** Target group monitoring: *Request count* and *Target response time* during the test
- [ ] **T5-4** The summary of your `ab` output
- [ ] **T5-5** Your answers to the five questions in 5.3

---

## Saving budget between sessions

- **Stop the RDS database** (it restarts by itself after 7 days) and the **bastion**.
- **Auto Scaling group:** set desired and minimum to **0**. The group terminates the web servers. Set it back to 2 when you continue. Don't stop the instances by hand: the group would replace them.
- The bastion gets a **new public IP** after a stop and start.
- The load balancer and the NAT gateway keep costing money. After your last tier, delete everything in this order: Auto Scaling group, load balancer, target group, instances, RDS database (no final snapshot), **NAT gateway**, then **release the Elastic IP**.
