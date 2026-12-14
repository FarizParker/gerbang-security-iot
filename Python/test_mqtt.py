import paho.mqtt.client as mqtt

BROKER = "172.20.10.4"
PORT = 1883

def on_connect(client, userdata, flags, reason_code, properties):
    if reason_code == 0:
        print("Berhasil terhubung ke MQTT!")

        client.subscribe("gerbang/#")
        client.publish("gerbang/monitoring", "Python terhubung")
    else:
        print("MQTT gagal:", reason_code)

def on_message(client, userdata, message):
    print(
        "Topik:", message.topic,
        "| Pesan:", message.payload.decode()
    )

client = mqtt.Client(
    callback_api_version=mqtt.CallbackAPIVersion.VERSION2
)

client.on_connect = on_connect
client.on_message = on_message

print("Menghubungkan ke Mosquitto...")

client.connect(BROKER, PORT, 60)
client.loop_forever()