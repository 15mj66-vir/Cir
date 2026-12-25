# Oracle Cloud Always Free deployment

This is a deployment recipe, not proof that an Oracle VM has been provisioned.
It uses only Always Free-eligible resources. Never select paid shapes, paid
storage, paid load balancers, or paid support. Set a budget/usage alert where
available and verify the console labels every selected resource "Always Free".

## Recommended VM
- Shape: VM.Standard.A1.Flex (Arm), within the Always Free allocation: total
  2 OCPUs and 12 GB RAM.
- Image: Ubuntu LTS, marked Always Free eligible.
- Boot volume: 50 GB default, counted against the 200 GB total Always Free
  block-volume allowance.
- Networking: public subnet and SSH ingress restricted to your own IP.
- No managed database or paid load balancer is needed for this collector MVP.

Oracle documents 1,500 OCPU-hours and 9,000 GB-hours per month for A1, which
is equivalent to 2 OCPUs and 12 GB for a full month. Free capacity may not be
available in every home region at provisioning time. Oracle may reclaim idle
Always Free compute instances under its published utilization policy.

## Provision manually
1. Create/sign in to Oracle Cloud Free Tier: https://www.oracle.com/cloud/free/
2. Choose a home region and create a VM only after confirming the shape and
   boot volume show Always Free eligibility.
3. Keep the account in Free Tier / Always Free. Do not switch to Pay As You Go.
4. Download the SSH private key and keep it private; do not send it in chat.
5. Connect to the VM and install Git and Python 3.11+ (Ubuntu packages or
   deadsnakes only if needed), then clone this repository.
6. Run:
   `sudo bash deploy/oracle-cloud/install.sh`
7. Verify:
   `sudo systemctl status exchange-collector.service`
   `sudo journalctl -u exchange-collector.service -f`
   `sudo -u akhand /opt/akhand/venv/bin/akhand-exchange-data health --data-dir /var/lib/akhand/exchange`

## Cost guard
Do not create resources without the "Always Free" label. Do not add paid
network egress, paid database, premium images, paid support or trial-only
services. The deployment script itself creates no cloud resources and cannot
upgrade the account. If OCI asks for paid upgrade or billing authorization,
stop and ask the account owner.

## Operations
- systemd restarts the collector after process failure and starts it at boot.
- Polling interval is 15 minutes; this is best-effort EOD/archive polling, not
  tick streaming or guaranteed realtime data.
- Data is stored locally on the VM under `/var/lib/akhand/exchange`.
- Back up important data separately within free quotas. The VM and free service
  availability are not an uptime SLA.
- To inspect health: `akhand-exchange-data health --data-dir /var/lib/akhand/exchange`.
- To stop: `sudo systemctl disable --now exchange-collector.service`.

## Account-owner step required
Only the user can complete OCI account verification, accept provider terms,
and provision the VM in their own account. Do not share OTP, password, or
private SSH key in chat. After VM provisioning, the owner can run the script
or authorize a supported secure remote session.


## Private repository access
The install script's HTTPS clone works without credentials only if the repository is public.
If the repository is private, do not put a personal access token in the script or shell
history. Configure a read-only SSH deploy key on the repository, add its private key to
the VM's `/opt/akhand/.ssh` with mode 0600 and owner `akhand`, verify GitHub's host key,
then clone using the SSH URL. Keep the deploy key out of chat and source control.
