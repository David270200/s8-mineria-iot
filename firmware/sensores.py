"""Lectura del DHT22, el PIR y el potenciómetro en la Pico W."""

import dht
from machine import ADC, Pin

from config import PIN_DHT22, PIN_GAS_ADC, PIN_PIR

sensor_dht22 = None
sensor_pir = None
sensor_gas = None
presencia_actual = False


def actualizar_presencia(pin):
    """Actualiza el último estado cada vez que cambia la señal del PIR."""
    global presencia_actual

    presencia_actual = bool(pin.value())


def iniciar_sensores():
    """Configura los sensores y activa la interrupción del PIR."""
    global sensor_dht22, sensor_pir, sensor_gas

    sensor_dht22 = dht.DHT22(Pin(PIN_DHT22))
    sensor_pir = Pin(PIN_PIR, Pin.IN)
    sensor_gas = ADC(Pin(PIN_GAS_ADC))

    sensor_pir.irq(
        handler=actualizar_presencia,
        trigger=Pin.IRQ_RISING | Pin.IRQ_FALLING,
    )
    actualizar_presencia(sensor_pir)


def leer_sensores():
    """Devuelve una lectura con los cuatro campos acordados."""
    sensor_dht22.measure()
    valor_adc = sensor_gas.read_u16()

    return {
        "temperatura_c": sensor_dht22.temperature(),
        "humedad_pct": sensor_dht22.humidity(),
        "presencia": presencia_actual,
        "gas_sim_pct": round(valor_adc * 100 / 65535, 1),
    }