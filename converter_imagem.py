# Arquivo: converter_imagem.py
# (Rode este script no seu COMPUTADOR, não no ESP32)
# Converte imagens para o formato Vertical 1-bit (MONO_VLSB)

import PIL.Image
import os

def image_to_vlsb_buffer(img_path: str, resize: tuple[int, int] = (128, 64)):
    """
    Converte uma imagem para o formato Vertical 1-bit (MONO_VLSB)
    exigido pelo display SSD1306 no MicroPython.
    """
    
    # 1. Abre, redimensiona e converte para Monocromático (1-bit)
    image = PIL.Image.open(img_path)
    image = image.resize(resize)
    image = image.convert("1") # Converte para 1-bit (preto e branco)
    
    width, height = image.size
    pages = height // 8
    buffer = bytearray(width * pages) # Buffer final (128 * (64 // 8) = 1024 bytes)
    
    print(f"Convertendo '{img_path}' ({width}x{height})...")

    # 2. Lê a imagem na ordem VERTICAL (coluna por coluna)
    for x in range(width):
        for page in range(pages):
            byte = 0
            for y_bit in range(8): # 8 pixels por página/coluna
                y = page * 8 + y_bit
                
                # Pega o pixel (0 = preto, 255 = branco)
                # No formato "1" do Pillow, 0 é preto, 255 é branco.
                pixel_is_on = image.getpixel((x, y)) == 0 
                
                if pixel_is_on:
                    # Liga o bit correspondente (LSB)
                    byte |= (1 << y_bit) 
                    
            buffer[page * width + x] = byte
            
    return buffer, width, height

# --- SCRIPT PRINCIPAL ---
if __name__ == "__main__":
    input_folder = "imagens_originais"
    output_folder = "." # Salva os .bin na pasta raiz (spouty-firmware)
    
    if not os.path.exists(input_folder):
        os.makedirs(input_folder)
        print(f"Pasta '{input_folder}' criada. Adicione suas imagens (ex: 'rosto_feliz.png') lá e rode o script novamente.")
        exit()

    for filename in os.listdir(input_folder):
        if filename.lower().endswith((".png", ".bmp", ".jpg")):
            full_path = os.path.join(input_folder, filename)
            
            try:
                buffer_data, w, h = image_to_vlsb_buffer(full_path, resize=(128, 64))
                
                fn_only = filename.split('.')[0] # ex: 'rosto_feliz'
                output_path = os.path.join(output_folder, f"{fn_only}.bin")
                
                with open(output_path, "wb") as f:
                    f.write(buffer_data)
                    
                print(f"SUCESSO: '{filename}' convertido para '{output_path}' ({len(buffer_data)} bytes).")
                
            except Exception as e:
                print(f"ERRO ao converter '{filename}': {e}")