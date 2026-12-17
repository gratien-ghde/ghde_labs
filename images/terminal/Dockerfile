FROM ubuntu:24.04

RUN apt-get update \
 && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
      bash curl wget jq ca-certificates \
      dnsutils iputils-ping netcat-openbsd nmap \
      python3 python3-pip git openssl ttyd vim nano tree \
 && rm -rf /var/lib/apt/lists/*

RUN useradd -m -s /bin/bash student \
 && mkdir -p /home/student/workspace \
      /home/student/workspace/exercises \
      /home/student/workspace/projects \
      /home/student/workspace/exchange \
      /home/student/workspace/livrable \
      /opt/ghde \
      /opt/ressources \
      /opt/correction \
 && chown -R student:student /home/student/workspace \
 && chown root:root /opt/ghde /opt/ressources /opt/correction \
 && chmod 0755 /opt/ghde /opt/ressources /opt/correction \
 && printf '\n# GHDE participant banner\nif [[ $- == *i* ]] && [[ -n "${GHDE_PARTICIPANT_NAME:-}" ]]; then\n  echo ""\n  echo "============================================================"\n  echo " GHDE Cyber Lab - ${GHDE_PARTICIPANT_NAME}"\n  echo "============================================================"\nfi\n' >> /home/student/.bashrc \
 && chown student:student /home/student/.bashrc

COPY editor/ /opt/ghde/editor/
RUN chown -R root:root /opt/ghde/editor && chmod -R a-w /opt/ghde/editor

COPY entrypoint.sh /usr/local/bin/ghde-entrypoint
RUN chmod 0555 /usr/local/bin/ghde-entrypoint

ENV GHDE_HOME=/opt/ghde \
    GHDE_WORKSPACE=/home/student/workspace \
    GHDE_RESOURCES=/opt/ressources \
    GHDE_CORRECTION=/opt/correction \
    GHDE_EXERCISES=/home/student/workspace/exercises \
    GHDE_PROJECTS=/home/student/workspace/projects \
    GHDE_EXCHANGE=/home/student/workspace/exchange \
    GHDE_LIVRABLE=/home/student/workspace/livrable

EXPOSE 7681 7682
USER student
WORKDIR /home/student
CMD ["/usr/local/bin/ghde-entrypoint"]
