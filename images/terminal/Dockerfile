FROM ubuntu:24.04

RUN apt-get update \
 && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
      bash curl wget jq ca-certificates \
      dnsutils iputils-ping netcat-openbsd nmap \
      python3 python3-pip git openssl ttyd \
 && rm -rf /var/lib/apt/lists/*

RUN useradd -m -s /bin/bash student \
 && printf '\n# GHDE participant banner\nif [[ $- == *i* ]] && [[ -n "${GHDE_PARTICIPANT_NAME:-}" ]]; then\n  echo ""\n  echo "============================================================"\n  echo " GHDE Cyber Lab - ${GHDE_PARTICIPANT_NAME}"\n  echo "============================================================"\nfi\n' >> /home/student/.bashrc \
 && chown student:student /home/student/.bashrc

EXPOSE 7681
USER student
WORKDIR /home/student
CMD ["ttyd", "-p", "7681", "-W", "bash"]
