# Running the app on a free Oracle Cloud server

**Goal:** the backend runs 24/7 on Oracle's free server, so a sleeping laptop no longer stops anything. That covers:
- data recording;
- the scalping engine and practice trades;
- ATC paper trading;
- the evening training.

Every change we make on the laptop is sent to the server with one command.

**What runs where after the switch**

| Laptop | Oracle server (always on, India time) |
|---|---|
| Code changes, research, viewing the dashboard | Angel login at about 09:00, live stream, per-second recording |
| **Viewer mode:** no live jobs, so no duplicate paper trades | Scalping engine and practice trades, ATC paper trades |
| | Evening order-flow build and training, verdict checkpoints |

Security:
- Only SSH (port 22) is open to the internet.
- The dashboard is opened through an encrypted SSH tunnel, so nobody else can see it.
- Credentials stay in `.env` files that you copy yourself. They never go into git or chat.

---

## Step 1: Create the Oracle account (you, about 15 minutes)
1. Go to **cloud.oracle.com**, click **Sign up / Start for free**.
2. **Home region: India West (Mumbai)** or **India South (Hyderabad)**. Free servers exist only in your home region, and
   the home region cannot be changed later.
3. Card verification: Oracle places a small temporary hold to verify the card. **Always Free** resources are not charged.
4. Optional but recommended: after sign-up, upgrade the account to **Pay As You Go**. It stays ₹0 while you use only
   Always Free resources, and it stops Oracle from reclaiming "idle" free servers. Then add a **budget alert of ₹1**
   (Billing → Budgets) so you'd be emailed if anything ever started costing money.

## Step 2: Create the server (you, about 5 minutes)
1. Menu → **Compute → Instances → Create instance**. Name: `nifty`.
2. **Image:** Change image → **Canonical Ubuntu 24.04**.
3. **Shape:** Change shape → **Ampere → VM.Standard.A1.Flex**, **2 OCPU, 12 GB memory**. It's labelled *Always Free
   eligible*.
4. **Networking:** keep the defaults (new network, **assign a public IPv4 address**: yes).
5. **SSH keys:** choose **Generate a key pair for me** and click **Save private key**. Keep that `.key` file safe; it is
   the key to your server.
6. Click **Create**. If you see *"Out of capacity"*, pick another *availability domain* on the same page, or try again
   later or at night. This is common with free servers.
7. When the instance shows **Running**, copy its **Public IP address**.

## Step 3: Connect the laptop and deploy (one command, about 15 minutes, mostly waiting)
Open PowerShell in `C:\Users\HarshadP\Downloads\Stock\optionscorrectworking2` and run (with your IP and key file):
```powershell
powershell -ExecutionPolicy Bypass -File .\deploy\oracle_first_setup.ps1 -ServerIP 1.2.3.4 -KeyPath "C:\Users\HarshadP\Downloads\ssh-key-2026-11-25.key"
```
It does all of this automatically:
- stores the key safely in `C:\Users\HarshadP\.ssh`;
- creates the shortcut name `nifty-oracle`;
- sets the server to India time;
- installs Python and Node;
- creates the push-to-deploy repository;
- builds and starts both services.

## Step 4: Copy your `.env` to the server (you)
The server needs the same Angel (and, later, ICICI) keys. Copy the file yourself; it travels encrypted over SSH:
```powershell
scp .env nifty-oracle:nifty/.env
```
```powershell
ssh nifty-oracle "sudo systemctl restart nifty-ml nifty-web"
```
Angel's static-IP rule applies to *placing orders*. This app only reads market data, so no IP registration is needed.

## Step 5: Move the history and switch the laptop to viewer mode (once, outside market hours)
Run after 15:45 on a weekday, or any time at the weekend:
```powershell
powershell -ExecutionPolicy Bypass -File .\deploy\upload_data.ps1
```
It does three things:
- uploads the database (market history, real option prices, ATC paper records), the recorded order-flow data and ATC's
  model data;
- restarts the server with them;
- puts the laptop in **viewer mode** (its ML server keeps running but with no live jobs).

## Step 6: Check it and use it
- **Health check:**
  ```powershell
  powershell -ExecutionPolicy Bypass -File .\deploy\server_status.ps1
  ```
  It shows the server's clock (must be IST), both services `active`, the recorder status and the scalping decision.
- **Open the live dashboard:** the browser opens `http://localhost:3100`. Keep the small black window open while you use
  it.
  ```powershell
  powershell -ExecutionPolicy Bypass -File .\deploy\open_dashboard.ps1
  ```
- **Server logs:**
  ```powershell
  powershell -ExecutionPolicy Bypass -File .\deploy\server_logs.ps1
  ```

## Every day after that
**Nothing.** The server logs in to Angel at about 09:00, records, trades on paper and trains after 15:35 by itself, also
after a server reboot. Your laptop can sleep, travel or be switched off.

## When we change the app
Claude commits the change on the laptop and runs:
```powershell
powershell -ExecutionPolicy Bypass -File .\deploy\push_to_oracle.ps1
```
The server then:
- updates the code;
- reinstalls Python packages only if they changed;
- rebuilds the dashboard only if it changed;
- restarts.

Pushing during market hours pauses recording for about 30 seconds, so changes are normally pushed outside market hours.

To bring the server's latest data to the laptop (for research or a backup):
```powershell
powershell -ExecutionPolicy Bypass -File .\deploy\pull_data.ps1
```

## Undo / go back to the laptop
Delete the file `LAPTOP_VIEWER_MODE` in the project folder and restart the laptop stack (or reboot). The laptop then runs
the live jobs again. Stop the server's jobs first (`ssh nifty-oracle "sudo systemctl stop nifty-ml nifty-web"`) so the
two never run at the same time.
