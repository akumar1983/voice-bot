#!/usr/bin/env bash
#
# Installs and starts the whole Shakti Pumps voice bot on one Ubuntu server:
# LiveKit, LiveKit's phone service, the bot, the web tester and https.
#
#   sudo bash setup.sh
#
# It is safe to run again. Your answers are kept in .env and are not asked twice.

set -Eeuo pipefail
cd "$(dirname "$(readlink -f "$0")")"

ENV_FILE=.env
STEPS=9
step_number=0

step() { step_number=$((step_number + 1)); printf '\n[%d/%d] %s\n' "$step_number" "$STEPS" "$1"; }
info() { printf '      %s\n' "$1"; }
warn() { printf '      WARNING: %s\n' "$1"; }
fail() { printf '\nSTOPPED: %s\n' "$1" >&2; exit 1; }
trap 'printf "\nSTOPPED: step %d failed at line %d. Fix the message above, then run the script again.\n" "$step_number" "$LINENO" >&2' ERR

# Reading and writing .env

get() { sed -n "s/^$1=//p" "$ENV_FILE" | tail -n 1 | sed "s/^'\(.*\)'$/\1/"; }

put() {
  local name=$1 value=$2 temporary
  [[ $value != *"'"* && $value != *$'\n'* ]] || fail "$name cannot contain a single quote (')."
  temporary=$(mktemp "$ENV_FILE.XXXXXX")
  grep -v "^$name=" "$ENV_FILE" > "$temporary" || true
  printf "%s='%s'\n" "$name" "$value" >> "$temporary"
  chmod 600 "$temporary"
  mv "$temporary" "$ENV_FILE"
}

# ask NAME "Question" [secret]: keeps an earlier answer, otherwise asks until one is given.
ask() {
  local name=$1 question=$2 answer=
  [[ -z $(get "$name") ]] || return 0
  [[ -t 0 ]] || fail "$name is empty in .env, and there is no keyboard to ask for it."
  while [[ -z $answer ]]; do
    if [[ ${3:-} == secret ]]; then
      read -rsp "      $question (hidden while you type): " answer; echo
    else
      read -rp "      $question: " answer
    fi
    answer=$(tr -d '[:space:]' <<< "$answer")
  done
  put "$name" "$answer"
}

random() { od -An -N"$1" -tx1 /dev/urandom | tr -d ' \n'; }

export COMPOSE_PROGRESS=quiet
compose() { docker compose "$@"; }

# wait_for "What" seconds command...
wait_for() {
  local what=$1 seconds=$2 end
  shift 2
  end=$((SECONDS + seconds))
  until "$@" > /dev/null 2>&1; do
    if ((SECONDS >= end)); then return 1; fi
    sleep 2
  done
  info "$what: OK"
}

# ---------------------------------------------------------------------------

step "Checking the server"
[[ $EUID -eq 0 ]] || fail "Run it as administrator: sudo bash setup.sh"
# shellcheck source=/dev/null
. /etc/os-release
[[ ${ID:-} == ubuntu ]] || fail "This script is for Ubuntu. This server runs ${PRETTY_NAME:-something else}."
for file in agent.py server.py compose.yaml Dockerfile; do
  [[ -f $file ]] || fail "$file is missing. Keep setup.sh inside the shakti-voice-bot folder."
done
memory_gb=$(awk '/MemTotal/ { printf "%.0f", $2 / 1048576 }' /proc/meminfo)
disk_gb=$(df --output=avail -BG . | tail -n 1 | tr -dc '0-9')
info "$PRETTY_NAME, $(nproc) CPU cores, ${memory_gb} GB memory, ${disk_gb} GB free disk"
((disk_gb >= 8)) || fail "At least 8 GB of free disk space is needed."
if (($(nproc) < 4 || memory_gb < 7)); then
  warn "LiveKit suggests 4 cores and 8 GB. A smaller server is fine for testing only."
fi

step "Installing basic tools"
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
apt-get install -y -qq ca-certificates curl iproute2 > /dev/null
info "Done"

step "Installing Docker"
if docker compose version > /dev/null 2>&1; then
  info "Already installed"
else
  installer=$(mktemp)
  curl -fsSL https://get.docker.com -o "$installer"
  sh "$installer" > /dev/null
  rm -f "$installer"
  docker compose version > /dev/null || fail "Docker was installed but Docker Compose is missing."
  info "Installed"
fi
if command -v systemctl > /dev/null && [[ -d /run/systemd/system ]]; then
  systemctl enable --now docker > /dev/null 2>&1
fi
docker info > /dev/null 2>&1 || fail "Docker is not running. Try: systemctl status docker"

step "Collecting your settings"
[[ -f $ENV_FILE ]] || cp .env.example "$ENV_FILE"
chmod 600 "$ENV_FILE"
ask DOMAIN "Web address for the bot, for example voicebot.yourcompany.com"
domain=$(get DOMAIN)
domain=${domain#http://}; domain=${domain#https://}; domain=${domain%%/*}
[[ $domain =~ ^[A-Za-z0-9.-]+$ ]] || fail "'$domain' is not a valid web address. Correct DOMAIN in .env."
put DOMAIN "$domain"
ask SARVAM_API_KEY "Sarvam AI key" secret
if [[ -z $(get SIP_ADDRESS) && -t 0 ]]; then
  read -rp "      Do you have a phone line (SIP trunk) ready now? [y/N]: " answer
  if [[ $answer =~ ^[Yy] ]]; then
    ask SIP_USERNAME "SIP trunk user name"
    ask SIP_PASSWORD "SIP trunk password" secret
    ask SIP_CALLER_NUMBER "Your phone number with country code, for example +912212345678"
    # Asked last, so that a half-finished answer never switches phone calls on.
    ask SIP_ADDRESS "SIP trunk address, for example 12345.zt.plivo.com"
  else
    info "Skipped. Web calls will work. Run this script again when you have a phone line."
  fi
fi
info "Saved in $PWD/$ENV_FILE"

step "Creating passwords and configuration"
if [[ -z $(get LIVEKIT_API_KEY) || -z $(get LIVEKIT_API_SECRET) || $(get LIVEKIT_URL) != ws://127.0.0.1:7880 ]]; then
  put LIVEKIT_API_KEY "API$(random 8)"
  put LIVEKIT_API_SECRET "$(random 32)"
  put LIVEKIT_URL "ws://127.0.0.1:7880"
fi
put LIVEKIT_PUBLIC_URL "wss://$domain"
[[ -n $(get TESTER_PASSWORD) ]] || put TESTER_PASSWORD "$(random 10)"
public_ip=${PUBLIC_IP:-$(curl -4fsS --max-time 10 https://checkip.amazonaws.com || curl -4fsS --max-time 10 https://api.ipify.org || true)}
public_ip=$(tr -d '[:space:]' <<< "$public_ip")
[[ $public_ip =~ ^([0-9]{1,3}\.){3}[0-9]{1,3}$ ]] \
  || fail "Could not find this server's public IP address. Run: sudo PUBLIC_IP=1.2.3.4 bash setup.sh"
info "Public IP address: $public_ip"

mkdir -p generated
chmod 700 generated
umask_before=$(umask)
umask 077
cat > generated/livekit.yaml <<YAML
port: 7880
bind_addresses: ["127.0.0.1"]
rtc:
  tcp_port: 7881
  port_range_start: 50000
  port_range_end: 60000
  use_external_ip: false
  node_ip: $public_ip
  advertise_internal_ip: true
redis:
  address: 127.0.0.1:6390
keys:
  $(get LIVEKIT_API_KEY): $(get LIVEKIT_API_SECRET)
YAML
cat > generated/sip.yaml <<YAML
api_key: $(get LIVEKIT_API_KEY)
api_secret: $(get LIVEKIT_API_SECRET)
ws_url: ws://127.0.0.1:7880
redis:
  address: 127.0.0.1:6390
sip_port: 5060
rtp_port: 10000-20000
nat_1_to_1_ip: $public_ip
hide_inbound_port: true
YAML
cat > generated/Caddyfile <<CADDY
$domain {
	# Browser calls go to LiveKit. Everything else goes to the web tester.
	handle /rtc* {
		# The browser also sends the tester's password here, which LiveKit would refuse.
		@password header Authorization Basic*
		request_header @password -Authorization
		reverse_proxy 127.0.0.1:7880
	}
	handle {
		reverse_proxy 127.0.0.1:8000
	}
}
CADDY
umask "$umask_before"
# compose.yaml uses this to restart a service only when its configuration changed.
put CONFIG_HASH "$(cat generated/* | sha256sum | cut -c1-16)"
info "Written to $PWD/generated"

step "Checking the web address and ports"
if [[ ${SKIP_DNS_CHECK:-} != 1 ]]; then
  found=$(getent ahostsv4 "$domain" | awk '{ print $1 }' | sort -u | tr '\n' ' ' || true)
  [[ " $found" == *" $public_ip "* ]] || fail "$domain does not point to this server yet.
Add an A record for $domain with the value $public_ip at your domain provider.
It points to: ${found:-nothing}. Wait a few minutes, then run this script again."
  info "$domain points to this server"
fi
if [[ -z $(compose ps -q 2> /dev/null) ]]; then
  for port in 80 443 5060 6390 7880 7881 8000 8081; do
    user=$(ss -Hltnp "sport = :$port" | grep -o 'users:(("[^"]*' | cut -d'"' -f2 | head -n 1 || true)
    [[ -z $user ]] || fail "Port $port is already used by '$user'. Stop that program, then run this script again."
  done
  info "The ports are free"
fi

step "Opening the firewall"
if command -v ufw > /dev/null && ufw status | grep -q '^Status: active'; then
  for rule in 80/tcp 443/tcp 7881/tcp 50000:60000/udp 5060/udp 5060/tcp 10000:20000/udp; do
    ufw allow "$rule" comment 'shakti voice bot' > /dev/null
  done
  info "Opened the ports in Ubuntu's firewall"
else
  info "Ubuntu's firewall is off, so there is nothing to change on the server"
fi

step "Building and starting everything (the first time takes a few minutes)"
compose pull --quiet --ignore-buildable --policy missing
compose build --quiet
compose up -d --remove-orphans
info "Started"

step "Testing"
problems=0
problem() { warn "$1"; problems=$((problems + 1)); }
bot_ready() { compose logs --no-log-prefix bot | grep -q 'registered worker'; }
page_ready() {
  local code
  # shellcheck disable=SC2086  # CURL_OPTIONS holds several words
  code=$(curl -sS -o /dev/null -w '%{http_code}' --noproxy '*' --max-time 5 ${CURL_OPTIONS:-} \
    --resolve "$domain:443:127.0.0.1" "https://$domain/") && [[ $code == 401 ]]
}
phone_ready() { [[ -n $(ss -Hlun 'sport = :5060') ]]; }
wait_for "LiveKit" 60 curl -fsS --noproxy '*' http://127.0.0.1:7880/ || problem "LiveKit is not answering. See: docker compose logs livekit"
wait_for "Phone service" 60 phone_ready || problem "The phone service did not start. See: docker compose logs phone"
wait_for "Voice bot" 90 bot_ready || problem "The bot did not connect to LiveKit. See: docker compose logs bot"
wait_for "Web page and https" 120 page_ready || problem "The https page is not ready. Check that ports 80 and 443 are open in your hosting provider's firewall. See: docker compose logs https"
compose exec -T bot python -m shakti.check || problem "Sarvam did not pass every check. See the lines above."

cat <<DONE

----------------------------------------------------------------------
$( ((problems == 0)) && echo "Setup finished. Everything passed." || echo "Setup finished with $problems problem(s). See the warnings above." )

  Web tester:  https://$domain
  User name:   tester
  Password:    $(get TESTER_PASSWORD)
  Phone calls: $([[ -n $(get SIP_ADDRESS) ]] && echo "on" || echo "off, run this script again when you have a phone line")

If your hosting provider has its own firewall (AWS, Azure, Google and most
others do), open these incoming ports there. This script cannot do that:

  TCP  80, 443, 5060, 7881
  UDP  5060, 10000-20000, 50000-60000
----------------------------------------------------------------------
DONE
((problems == 0)) || exit 1
