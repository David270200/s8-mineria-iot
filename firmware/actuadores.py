# actuadores.py · Integrante 2
# LED RGB, buzzer (PWM) y servo de la compuerta.
from machine import Pin, PWM
import config

# Wokwi usa por defecto LED RGB de cátodo común (1 = encendido).
# Si el diagram.json del integrante 1 usa ánodo común, cambiar a True.
LED_ANODO_COMUN = False

BUZZER_FREQ_HZ = 2000
BUZZER_DUTY_ON = 32768   # 50 %
SERVO_FREQ_HZ = 50

_rojo = _verde = _azul = None
_buzzer = None
_servo = None
_angulo_actual = None

# Colores (r, g, b)
COLOR_VERDE = (0, 1, 0)
COLOR_AMARILLO = (1, 1, 0)
COLOR_ROJO = (1, 0, 0)
COLOR_APAGADO = (0, 0, 0)


def iniciar_actuadores():
    global _rojo, _verde, _azul, _buzzer, _servo
    _rojo = Pin(config.PIN_LED_ROJO, Pin.OUT)
    _verde = Pin(config.PIN_LED_VERDE, Pin.OUT)
    _azul = Pin(config.PIN_LED_AZUL, Pin.OUT)
    _buzzer = PWM(Pin(config.PIN_BUZZER))
    _buzzer.freq(BUZZER_FREQ_HZ)
    _buzzer.duty_u16(0)
    _servo = PWM(Pin(config.PIN_SERVO))
    _servo.freq(SERVO_FREQ_HZ)
    set_led(COLOR_APAGADO)
    set_buzzer(False)
    set_compuerta(False)


def set_led(color):
    r, g, b = color
    if LED_ANODO_COMUN:
        r, g, b = 1 - r, 1 - g, 1 - b
    _rojo.value(r)
    _verde.value(g)
    _azul.value(b)


def set_buzzer(encendido):
    _buzzer.duty_u16(BUZZER_DUTY_ON if encendido else 0)


def _angulo_a_duty(angulo):
    # Pulso de 0.5 ms (0°) a 2.5 ms (180°) sobre periodo de 20 ms
    pulso_ms = 0.5 + (angulo / 180.0) * 2.0
    return int(pulso_ms / 20.0 * 65535)


def set_compuerta(abierta):
    global _angulo_actual
    angulo = (config.ANGULO_COMPUERTA_ABIERTA if abierta
              else config.ANGULO_COMPUERTA_CERRADA)
    if angulo != _angulo_actual:      # solo mover si cambia
        _servo.duty_u16(_angulo_a_duty(angulo))
        _angulo_actual = angulo


def aplicar_salidas(estado, compuerta_abierta):
    """estado: 'NORMAL' | 'ALERTA' | 'CRITICO'. La compuerta la decide control.py."""
    if estado == "CRITICO":
        set_led(COLOR_ROJO)
        set_buzzer(True)
    elif estado == "ALERTA":
        set_led(COLOR_AMARILLO)
        set_buzzer(False)
    else:
        set_led(COLOR_VERDE)
        set_buzzer(False)
    set_compuerta(compuerta_abierta)
