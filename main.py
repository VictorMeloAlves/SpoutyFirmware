HEADERS = {'Content-Type': 'application/json', 'User-Agent': 'MicroPython ESP32'}
import gc
import network
import urequests
import json
import time
from machine import Pin, ADC, I2C
import random
import bh1750
import ssd1306
import framebuf
import socket
import select
import uos

# --- DADOS DE CONFIGURAÇÃO ---

API_URL_STATUS_LED = "https://spouty.onrender.com/api/led/status"
API_URL_SENSOR_DATA = "https://spouty.onrender.com/api/sensordata"

global_led_status = 'off'
global_plant_status = 'Iniciando...'

# Nomes dos arquivos de bitmap
FACE_FELIZ_FILE = "spouty_feliz.bin"
FACE_TRISTE_FILE = "spouty_triste.bin"
FACE_DORMINDO_FILE = "spouty_dormindo.bin"
FACE_CHEIO_FILE = "spouty_cheio.bin"      
FACE_PRECISA_SOL_FILE = "spouty_triste.bin"
FACE_SOL_FILE = "spouty_sol.bin"

face_buffer = bytearray(1024)
face_fb = framebuf.FrameBuffer(face_buffer, 128, 64, framebuf.MONO_VLSB)

led = Pin(13, Pin.OUT)

# I2C
i2c = None
sensor_luz = None
display = None
try:
    # O barramento I2C é inicializado
    i2c = I2C(scl=Pin(22), sda=Pin(21))
    print("I2C Bus inicializado.")
    
    # Inicializa o Sensor de Luz (BH1750)
    time.sleep_ms(100)
    sensor_luz = bh1750.BH1750(i2c, addr=0x23)
    print("Sensor BH1750 inicializado com sucesso.")
    
    # Inicializa o Display (OLED SSD1306)
    time.sleep_ms(100)
    display = ssd1306.SSD1306_I2C(128, 64, i2c, addr=0x3C)
    print("Display OLED (SSD1306) inicializado.")
    
    # Limpa o display e mostra a mensagem de início
    display.fill(0) # pixel apagado
    display.text("Spouty", 36, 20, 1) # pixel aceso
    display.text("Iniciando...", 24, 35, 1)
    display.show() # Atualiza a tela
    print("Display OK.")
    
except Exception as e:
    print(f"ERRO CRÍTICO no barramento I2C (Sensor ou Display): {e}")

# ============================================================

    # Configura o pino ADC para o sensor UV
try:
    adc_uv = ADC(Pin(34))
    adc_uv.atten(ADC.ATTN_11DB) 
    print("Pino ADC para UV (GPIO 34) configurado.")
except Exception as e:
    print(f"ERRO ao configurar ADC para UV: {e}")
    adc_uv = None # Define como None se falhar

# ============================================================

# Configura o pino ADC para o sensor de Umidade
adc_umidade = None
try:
    adc_umidade = ADC(Pin(32))
    adc_umidade.atten(ADC.ATTN_11DB) 
    print("Pino ADC para Umidade (GPIO 32) configurado.")
except Exception as e:
    print(f"ERRO ao configurar ADC para Umidade: {e}")
    adc_umidade = None # Define como None se falhar

# =========================================================
#          *** VALORES DE CALIBRAÇÃO ***
# =========================================================
# Valores do sesnor de umidade para serem calibrados

VALOR_SENSOR_SECO = 3950 # Valor lido com o sensor totalmente no ar
VALOR_SENSOR_MOLHADO = 500 # Valor lido com o sensor totalmente submerso em água
# =========================================================


# --- FIM DA CONFIGURAÇÃO ---

# CONEXÃO WIFI
CONFIG_FILE = 'wifi_config.json'

def start_access_point():
    """Cria uma rede Wi-Fi para configuração."""
    print("Iniciando Modo de Configuração (AP)...")
    ap = network.WLAN(network.AP_IF)
    ap.active(True)
    ap.config(essid='Spouty-Setup', password='spoutyadmin') # Senha da rede do vaso
    
    print(f"Rede criada: Spouty-Setup (IP: {ap.ifconfig()[0]})")
    
    # Inicia um servidor web simples para receber os dados
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.bind(('', 80))
    s.listen(1)
    
    while True:
        # Exibe no OLED que está esperando configuração
        if display:
            display.fill(0)
            display.text("MODO CONFIG", 20, 20, 1)
            display.text("Conecte no Wi-Fi:", 0, 40, 1)
            display.text("Spouty-Setup", 10, 50, 1)
            display.show()
            
        conn, addr = s.accept()
        print('Conexão de', addr)
        request = conn.recv(1024).decode()
        
        # Procura pelas credenciais na URL (GET /configure?ssid=NOME&pass=SENHA)
        if 'GET /configure' in request:
            try:
                # Parse manual simples da URL
                params = request.split('?')[1].split(' ')[0]
                pairs = params.split('&')
                ssid = ''
                password = ''
                
                for p in pairs:
                    key, val = p.split('=')
                    if key == 'ssid': ssid = val.replace('%20', ' ') # Corrige espaços
                    if key == 'pass': password = val
                
                if ssid:
                    # Salva no arquivo JSON
                    config_data = {'ssid': ssid, 'password': password}
                    with open(CONFIG_FILE, 'w') as f:
                        json.dump(config_data, f)
                    
                    response = "HTTP/1.1 200 OK\n\nConfigurado! Reiniciando..."
                    conn.send(response.encode())
                    conn.close()
                    time.sleep(2)
                    machine.reset() # Reinicia para aplicar
            except Exception as e:
                print("Erro ao processar configuração:", e)
        
        conn.close()

def connect_wifi():
    """Tenta conectar usando arquivo de configuração ou inicia AP."""
    wlan = network.WLAN(network.STA_IF)
    wlan.active(True)
    
    ssid = ''
    password = ''
    
    # Tenta ler o arquivo de configuração
    try:
        with open(CONFIG_FILE, 'r') as f:
            config = json.load(f)
            ssid = config['ssid']
            password = config['password']
            print(f"Lendo configuração salva: {ssid}")
    except:
        print("Nenhuma configuração salva encontrada.")
        start_access_point() # Vai para o modo AP e nunca sai daqui
        return

    # Tenta conectar
    if not wlan.isconnected():
        print(f'Conectando a {ssid}...')
        wlan.connect(ssid, password)
        
        # Tenta por 15 segundos
        for _ in range(15):
            if wlan.isconnected(): break
            time.sleep(1)
            print('.', end='')
            
    if wlan.isconnected():
        print(f'\nConectado! IP: {wlan.ifconfig()[0]}')
        return True
    else:
        print("\nFalha ao conectar. Iniciando modo AP...")
        # Se falhar a conexão, apaga o arquivo e inicia o AP
        try: uos.remove(CONFIG_FILE)
        except: pass
        start_access_point()

#FIM DA CONEXÃO

# =================================================================
#              *** FUNÇÕES PARA OS SENSORES ***
# =================================================================

# Função para ler os sensores
def read_sensors():

    global sensor_luz
    global adc_uv
    global adc_umidade

    print(f"--- [Debug] Dentro de read_sensors, o objeto adc_umidade é: {adc_umidade} ---")

    print("Lendo dados dos sensores...")

    # ================== SENSOR LUZ =======================
    
    luz_lux = 0 # Valor padrão em caso de erro
    if sensor_luz:
        try:
            # Faz a leitura real do sensor BH1750
            luz_lux = sensor_luz.luminance(bh1750.BH1750_ONE_TIME_HIGH_RES_MODE)
            print(f"Leitura BH1750: {luz_lux:.2f} lux")
        except Exception as e:
            print(f"Erro ao ler BH1750: {e}")
    else:
        print("BH1750 não inicializado, pulando leitura de luz.")

# =================== SENSOR UV ===============================

    uv_index = 0.0 # Valor padrão em caso de erro
    if adc_uv:
        try:
            uv_raw = adc_uv.read()
            # Converte o valor bruto para Voltagem (0 a 3.3V)
            uv_voltage = uv_raw / 4095 * 3.3
            # Converte a Voltagem para Índice UV (aproximado)
            uv_index = max(0.0, uv_voltage / 0.1)
            print(f"Leitura UV: Raw={uv_raw}, Volts={uv_voltage:.3f} V, Index={uv_index:.2f}")
        except Exception as e:
            print(f"Erro ao ler sensor UV: {e}")
    else:
         print("ADC para UV não inicializado, pulando leitura de UV.")

    # ================== SENSOR UMIDADE =============================

    umidade_percent = 0.0 # Valor padrão em caso de erro
    if adc_umidade:
        try:
            umidade_raw = adc_umidade.read()
            # Converte o valor bruto para porcentagem usando a calibração
            umidade_percent = (VALOR_SENSOR_SECO - umidade_raw) / (VALOR_SENSOR_SECO - VALOR_SENSOR_MOLHADO)
            # Garante que o valor fique entre 0.0 e 1.0 (limita a faixa)
            umidade_percent = max(0.0, min(1.0, umidade_percent)) 

            print(f"Leitura Umidade: Raw={umidade_raw}, Percent={umidade_percent:.2f}")

        except Exception as e:
            print(f"Erro ao ler sensor de umidade: {e}")
    else:
         print("ADC para Umidade não inicializado, pulando leitura.")
    # =========================================================

    dados_sensores = {
        "luminosity": luz_lux,
        "soilMoisture": umidade_percent,
        "uvLevel": uv_index
    }
    
    # print para ver o pacote sendo enviado
    print(f"Dados a serem enviados: {dados_sensores}") 
    return dados_sensores

# Função para enviar os dados dos sensores para a nuvem
def send_sensor_data(data):
    response = None
    try:
        print(f"Enviando dados para a nuvem: {data}")
        print("--> URL de Sensores sendo chamada:", API_URL_SENSOR_DATA)
        
        # Limpa memória antes da requisição
        gc.collect()
        print(f"Memória livre antes do POST: {gc.mem_free()} bytes")

        # Faz a requisição POST
        response = urequests.post(
            API_URL_SENSOR_DATA,
            data=json.dumps(data),
            headers=HEADERS
        )

        print("Requisição POST enviada. Aguardando resposta...")
        print(f"Status da resposta recebida: {response.status_code}")

        response_text = ""
        try:
            response_text = response.text
            print("Resposta do servidor (sensores):", response_text)
        except Exception as e_text:
            print(f"Erro ao ler o texto da resposta: {e_text}")
            
    except Exception as e_req:
        print(f"ERRO GERAL durante a requisição POST: {e_req}")
        
    finally:
        # Garante que a conexão seja fechada, mesmo se houver erro
        if response:
            try:
                response.close()
                print("Conexão POST fechada.")
            except Exception as e_close:
                print(f"Erro ao fechar a conexão POST: {e_close}")
        gc.collect() # Limpa memória depois da requisição
        print(f"Memória livre após o POST: {gc.mem_free()} bytes")

def check_led_control():
    """Verifica o estado do LED E o status da planta no servidor."""
    global led, global_led_status, global_plant_status
    if not led: return

    response = None
    try:
        print("Sincronizando com o servidor (LED e Status)...")
        gc.collect()
        response = urequests.get(API_URL_STATUS_LED, headers=HEADERS, timeout=10)

        print(f"Status (Sync): {response.status_code}")

        if response.status_code == 200:
             data = response.json()

             command = data.get('state', 'off')
             global_led_status = command
             print(f"Ordem para o LED recebida: '{command}'")
             if command == 'on':
                 led.on()
             elif command == 'off':
                 led.off()
             status_from_server = data.get('plantStatus', 'DESCONHECIDO')
             global_plant_status = status_from_server
             print(f"Status da planta recebido: '{status_from_server}'")

    except Exception as e:
        print(f"ERRO GERAL durante GET (Sync): {e}")

    finally:
        if response:
            response.close()
        gc.collect()

# --- (FUNÇÃO DE DISPLAY) ---
def atualizar_display(sensor_data):
    """Atualiza o display OLED com o mascote gráfico."""
    global display, global_plant_status, face_buffer, face_fb
    if not display:
        return

    try:
        # Seleciona qual arquivo de rosto carregar
        file_to_load = FACE_FELIZ_FILE # Padrão
        
        if sensor_data['uvLevel'] > 1.0:
            file_to_load = FACE_SOL_FILE
        elif global_plant_status == "THIRSTY":
            file_to_load = FACE_TRISTE_FILE
        elif global_plant_status == "SLEEPING":
            file_to_load = FACE_DORMINDO_FILE
        elif global_plant_status == "OVERWATERED":
             file_to_load = FACE_CHEIO_FILE
        elif global_plant_status == "NEEDS_SUN_NOW":
             file_to_load = FACE_PRECISA_SOL_FILE
        elif global_plant_status == "HAPPY" or global_plant_status == "SAD_NEEDS_SUN":
             file_to_load = FACE_FELIZ_FILE
        
        # Carrega o arquivo do disco para o buffer de memória
        try:
            with open(file_to_load, "rb") as f:
                f.readinto(face_buffer)
        except OSError as e:
            print(f"Erro ao carregar bitmap '{file_to_load}': {e}")
            display.fill(0)
            display.text("Erro: Rosto", 0, 10, 1)
            display.text(f"nao encontrado.", 0, 20, 1)
            display.show()
            return
            
        # Desenha o rosto na tela
        display.fill(0) # Limpa a tela
        display.blit(face_fb, 0, 0)
        display.show() # Atualiza a tela
        
        print(f"Display atualizado com o gráfico: {file_to_load}")

    except Exception as e:
        print(f"Erro ao atualizar display: {e}")

# --- LÓGICA PRINCIPAL  ---
print("Iniciando o programa Spouty...")
connect_wifi()

# contador para não enviar os dados a cada segundo
cycle_counter = 0
SEND_DATA_INTERVAL = 1 # Enviar dados a cada 1 ciclo

while True:
    # A cada ciclo (4 segundos), verificamos o controle do LED
    check_led_control()

    # A cada 1 ciclo, lemos e enviamos os dados dos sensores
    if cycle_counter % SEND_DATA_INTERVAL == 0:
        sensor_readings = read_sensors()
        send_sensor_data(sensor_readings)
        atualizar_display(sensor_readings)

    cycle_counter += 1
    print("Aguardando 4 segundos para o próximo ciclo...")
    time.sleep(4)