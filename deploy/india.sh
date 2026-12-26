#!/bin/bash
# Installs Intelligent Trading on the owner's own Ubuntu server and brings all records from the old one.
# The app's screen makes the full line: और > जोखिम > ले जाने का code. Safe to run again.
set -euo pipefail
OLD=${1:?"ऐप की screen से पूरी लाइन copy करें"}; KEY=${2:?"ऐप की screen से पूरी लाइन copy करें"}
REPO=${IAT_REPO:-https://github.com/15mj66-vir/Cir}; BRANCH=${IAT_BRANCH:-intelligent-ai-trading}
D=/opt/iat; T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
say() { echo; echo "▶ $*"; }
die() { echo; echo "✖ $*"; echo "पुराना ऐप वैसे ही चल रहा है, कुछ नहीं बिगड़ा।"; exit 1; }
[ "$(id -u)" = 0 ] || die "यह लाइन sudo के साथ चलाएँ।"
IP=${IAT_IP:-$(curl -fsS4 -m 20 https://checkip.amazonaws.com)} || die "server का IP नहीं मिला।"
C=$(curl -fsS4 -m 15 https://ipinfo.io/country 2>/dev/null || true)
[ -z "$C" ] || [ "$C" = IN ] || [ "${IAT_ANYWHERE:-}" = 1 ] || die "यह server भारत में नहीं है ($C)। Mumbai वाला server बनाएँ।"
HOST=${IAT_SITE:-${IP//./-}.sslip.io}

say "1/5 ज़रूरी programs"
export DEBIAN_FRONTEND=noninteractive
if ! command -v docker >/dev/null || ! command -v git >/dev/null; then apt-get update -qq; apt-get install -y -qq docker.io git curl >/dev/null; systemctl enable --now docker >/dev/null 2>&1 || true; fi
if [ "$(awk '/MemTotal/{print $2}' /proc/meminfo)" -lt 3000000 ] && [ ! -e /swapfile ]; then fallocate -l 2G /swapfile && chmod 600 /swapfile && mkswap /swapfile >/dev/null && swapon /swapfile && echo "/swapfile none swap sw 0 0" >> /etc/fstab || rm -f /swapfile; fi

say "2/5 ऐप का code (2 से 4 मिनट)"
mkdir -p $D/data; chmod 700 $D $D/data
[ -d $D/src/.git ] || git clone -q --depth 1 -b "$BRANCH" "$REPO" $D/src
git -C $D/src fetch -q --depth 1 origin "$BRANCH"; git -C $D/src reset -q --hard FETCH_HEAD
docker build -q ${IAT_BUILD:-} -t iat:now $D/src >/dev/null || die "code तैयार नहीं हुआ।"

say "3/5 सारा रिकॉर्ड ला रहे हैं"
if [ -e $D/data/iat.db ] && [ -e $D/live ]; then die "इस server पर ऐप पहले से चल रहा है।"; fi
curl -fsS ${IAT_CURL:-} -m 900 --retry 2 -H "x-move: $KEY" -o "$T/d.tgz" "$OLD/api/move/data" || die "code पुराना हो गया है। ऐप से नया code बनाकर फिर चलाएँ।"
docker rm -f iat iat-web >/dev/null 2>&1 || true
rm -rf $D/data; mkdir -m 700 $D/data; tar -xzf "$T/d.tgz" -C $D/data --no-same-owner; mv $D/data/server.env $D/server.env; echo "IAT_HOST=$HOST" >> $D/server.env; chmod 600 $D/server.env
[ -s $D/data/iat.db ] || die "रिकॉर्ड पूरा नहीं आया।"

cat > $D/run.sh <<'R'
#!/bin/bash
docker rm -f iat >/dev/null 2>&1; docker network create iat >/dev/null 2>&1
exec docker run -d --name iat --restart always --network iat --env-file /opt/iat/server.env -v /opt/iat/data:/data --log-opt max-size=10m --log-opt max-file=3 "${1:-iat:now}"
R
cat > $D/ok.sh <<'R'
#!/bin/bash
# Waits until the app answers that it is well.
for i in $(seq 60); do docker exec iat python -c "import urllib.request as u;u.urlopen('http://127.0.0.1:8080/health',timeout=5)" >/dev/null 2>&1 && exit 0; sleep 5; done; exit 1
R
cat > $D/update.sh <<R
#!/bin/bash
# New code from the owner's own repository, never while the NSE is open. A version that does not start is put back.
[ "\$(TZ=Asia/Kolkata date +%u)" -lt 6 ] && H=\$(TZ=Asia/Kolkata date +%H%M) && [ "\$H" -ge 0845 ] && [ "\$H" -lt 1545 ] && exit 0
cd $D/src && git fetch -q --depth 1 origin $BRANCH && [ "\$(git rev-parse HEAD)" != "\$(git rev-parse FETCH_HEAD)" ] || exit 0
[ "\$(cat $D/bad 2>/dev/null)" = "\$(git rev-parse FETCH_HEAD)" ] && exit 0
O=\$(git rev-parse HEAD); N=\$(git rev-parse FETCH_HEAD); git reset -q --hard \$N; docker tag iat:now iat:old
docker build -q -t iat:now $D/src >/dev/null && $D/run.sh >/dev/null && $D/ok.sh && { docker image prune -f >/dev/null; exit 0; }
echo \$N > $D/bad; git reset -q --hard \$O; docker tag iat:old iat:now; $D/run.sh >/dev/null
R
chmod 755 $D/*.sh

say "4/5 ऐप चालू कर रहे हैं"
$D/run.sh >/dev/null; $D/ok.sh || { docker logs --tail 15 iat; docker rm -f iat >/dev/null; die "ऐप चालू नहीं हुआ। ऊपर की लाइनों का screenshot भेजें।"; }
printf '%s {\n%s\n encode gzip\n reverse_proxy iat:8080\n}\n' "$HOST" "${IAT_TLS:-}" > $D/Caddyfile
mkdir -p $D/caddy; docker run -d --name iat-web --restart always --network iat -p 80:80 -p 443:443 -v $D/Caddyfile:/etc/caddy/Caddyfile:ro -v $D/caddy:/data caddy:2 >/dev/null
for i in $(seq 36); do curl -fsS ${IAT_CURL:-} -m 8 "https://$HOST/health" >/dev/null 2>&1 && W=1 && break; sleep 5; done
if [ -z "${W:-}" ]; then docker rm -f iat >/dev/null; die "https://$HOST नहीं खुला। Networking में HTTPS (443) और HTTP (80) की rule जोड़ें, फिर यही लाइन दोबारा चलाएँ।"; fi

say "5/5 पुराने server का काम बंद"
curl -fsS ${IAT_CURL:-} -m 60 --retry 3 -H "x-move: $KEY" -H "content-type: application/json" -d "{\"url\":\"https://$HOST\"}" "$OLD/api/move/done" >/dev/null || { docker rm -f iat >/dev/null; die "पुराने ऐप को ख़बर नहीं मिली। नया code बनाकर फिर चलाएँ।"; }
touch $D/live
if [ -d /run/systemd/system ]; then
printf '[Service]\nType=oneshot\nExecStart=%s/update.sh\n' $D > /etc/systemd/system/iat-update.service
printf '[Timer]\nOnBootSec=10min\nOnUnitActiveSec=15min\n[Install]\nWantedBy=timers.target\n' > /etc/systemd/system/iat-update.timer
systemctl daemon-reload; systemctl enable --now iat-update.timer >/dev/null 2>&1
fi
echo; echo "✔ ऐप अब भारत में है: https://$HOST"; echo "✔ आपका Static IP: $IP"; echo "  Dhan के लिए: ऐप में असली order > Dhan में दर्ज करें। Angel One के लिए यही IP वहाँ डालें।"
