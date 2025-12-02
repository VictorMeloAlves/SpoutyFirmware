# Arquivo: bh1750.py
# Biblioteca simples para o sensor de luz BH1750 com MicroPython
import time
# Endereços I2C do dispositivo
BH1750_I2CADDR = 0x23  # Endereço padrão se ADDR estiver conectado ao GND
# BH1750_I2CADDR_ALT = 0x5C # Endereço alternativo se ADDR estiver conectado ao VCC

# Comandos
BH1750_POWER_DOWN = 0x00
BH1750_POWER_ON = 0x01
BH1750_RESET = 0x07
BH1750_CONTINUOUS_HIGH_RES_MODE = 0x10  # Resolução de 1 lux, 120ms
BH1750_CONTINUOUS_HIGH_RES_MODE_2 = 0x11 # Resolução de 0.5 lux, 120ms
BH1750_CONTINUOUS_LOW_RES_MODE = 0x13   # Resolução de 4 lux, 16ms
BH1750_ONE_TIME_HIGH_RES_MODE = 0x20     # Resolução de 1 lux, 120ms (Desliga depois)
BH1750_ONE_TIME_HIGH_RES_MODE_2 = 0x21    # Resolução de 0.5 lux, 120ms (Desliga depois)
BH1750_ONE_TIME_LOW_RES_MODE = 0x23      # Resolução de 4 lux, 16ms (Desliga depois)

class BH1750():
    """Classe para interagir com o sensor BH1750 via I2C."""

    def __init__(self, i2c, addr=BH1750_I2CADDR):
        self.i2c = i2c
        self.addr = addr
        self.power_on()
        self.reset()

    def _send_cmd(self, cmd):
        """Envia um comando para o dispositivo."""
        try:
            time.sleep_ms(10)
            self.i2c.writeto(self.addr, bytes([cmd]))
        except OSError as e:
            print(f"Erro ao enviar comando I2C para {hex(self.addr)}: {e}")

    def power_on(self):
        """Liga o sensor."""
        self._send_cmd(BH1750_POWER_ON)

    def power_down(self):
        """Desliga o sensor para economizar energia."""
        self._send_cmd(BH1750_POWER_DOWN)

    def reset(self):
        """Reseta o sensor."""
        self.power_on() # Precisa estar ligado para resetar
        self._send_cmd(BH1750_RESET)

    def luminance(self, mode=BH1750_ONE_TIME_HIGH_RES_MODE):
        """Realiza uma leitura de luminância."""
        # Garante que o sensor esteja ligado
        self.power_on()
        # Envia o comando do modo de leitura
        self._send_cmd(mode)
        # Espera o tempo de medição (varia com o modo, 120ms para alta res)
        # Para ONE_TIME modes, o tempo é crucial. Para CONTINUOUS, pode ser menor.
        if mode in (BH1750_ONE_TIME_HIGH_RES_MODE, BH1750_ONE_TIME_HIGH_RES_MODE_2,
                    BH1750_CONTINUOUS_HIGH_RES_MODE, BH1750_CONTINUOUS_HIGH_RES_MODE_2):
            import time
            time.sleep_ms(180) # Um pouco mais que 120ms por segurança
        else: # Low res mode
             import time
             time.sleep_ms(24) # Um pouco mais que 16ms

        # Lê 2 bytes do sensor
        try:
            data = self.i2c.readfrom(self.addr, 2)
        except OSError as e:
            print(f"Erro ao ler dados I2C de {hex(self.addr)}: {e}")
            return 0.0

        # Converte os 2 bytes para um valor de lux
        # A fórmula de conversão é: (byte1 * 256 + byte2) / 1.2
        # Para modos _2 (0.5 lux res), dividir por 2.4
        factor = 1.2 if mode != BH1750_CONTINUOUS_HIGH_RES_MODE_2 and mode != BH1750_ONE_TIME_HIGH_RES_MODE_2 else 2.4
        result = ((data[0] << 8) | data[1]) / factor

        # Se for modo ONE_TIME, o sensor se desliga, mas vamos garantir
        if mode in (BH1750_ONE_TIME_HIGH_RES_MODE, BH1750_ONE_TIME_HIGH_RES_MODE_2,
                    BH1750_ONE_TIME_LOW_RES_MODE):
             self.power_down()

        return result