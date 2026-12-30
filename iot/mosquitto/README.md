# MQTT broker (Mosquitto)

> You only need this if you do not want to use EMQX Cloud, see "MQTT broker" in the main ReadMe.

The Pis send door scans to this broker and Django reads them from it. Run it on the same computer as Django
(Ubuntu or WSL shown here). Port 8883 must be reachable for the Pis; nothing on a Pi has to be reachable.

## 1. Install and copy the settings

```bash
sudo apt install -y mosquitto
sudo mkdir -p /etc/mosquitto/certs
sudo cp acl /etc/mosquitto/acl
sudo cp mosquitto.conf /etc/mosquitto/mosquitto.conf
```

## 2. Create the certificates

Replace `192.168.1.20` with the address of this computer. It must be the same as `MQTT_HOST` on the Pi.

```bash
openssl req -x509 -newkey rsa:2048 -nodes -days 3650 -keyout ca.key -out ca.crt -subj "/CN=Discussion Room CA" \
  -addext "basicConstraints=critical,CA:TRUE" -addext "keyUsage=critical,keyCertSign,cRLSign"
openssl req -newkey rsa:2048 -nodes -keyout server.key -out server.csr -subj "/CN=mqtt"
echo "subjectAltName=DNS:localhost,IP:127.0.0.1,IP:192.168.1.20" > san.txt
openssl x509 -req -in server.csr -CA ca.crt -CAkey ca.key -CAcreateserial -days 825 -extfile san.txt -out server.crt
sudo cp ca.crt server.crt server.key /etc/mosquitto/certs/
```

Copy only `ca.crt` to the Pi (`MQTT_CA_CERT` in its `.env`). Keep both `.key` files private and out of Git.

## 3. Create the logins

One for Django, and one for every Pi. The name of a Pi must be its room code.

```bash
sudo mosquitto_passwd -c /etc/mosquitto/passwords backend
sudo mosquitto_passwd /etc/mosquitto/passwords ROOM-A
sudo chown -R mosquitto: /etc/mosquitto/passwords /etc/mosquitto/acl /etc/mosquitto/certs
sudo systemctl restart mosquitto
sudo journalctl -u mosquitto -n 20
```
