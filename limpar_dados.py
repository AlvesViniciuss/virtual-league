import csv
import os

# Configuração de Ligas para Remover (Futebol Feminino)
LIGAS_FEMININAS = [
    'Arkema PL', 'Barclays WSL', 'Calcio A Femminile', 'Ceska Liga Žen',
    'GPFBL', 'Liga F', 'Liga Portugal Feminino', 'NWSL',
    'Nederland Vrouwen Liga', 'Schweizer Damen Liga', "Scottish Women's League",
    'Sverige Liga', 'Google Pixel Frauen-Bundesliga'
]

def gerar_foto_url(ea_url):
    try:
        if not ea_url: return ""
        player_id = ea_url.strip().split('/')[-1]
        if not player_id.isdigit(): return ""
        id_str = player_id.zfill(6)
        p1 = id_str[:3]
        p2 = id_str[3:]
        return f"https://cdn.sofifa.net/players/{p1}/{p2}/25_120.png"
    except:
        return ""

def main():
    arquivo_entrada = 'all_players.csv'
    arquivo_saida = 'jogadores.csv'

    print(f"🧹 Iniciando processamento...")
    
    if not os.path.exists(arquivo_entrada):
        print(f"❌ ERRO: O arquivo '{arquivo_entrada}' não está nesta pasta.")
        return

    try:
        # utf-8-sig ignora caracteres estranhos do Excel/Windows
        with open(arquivo_entrada, mode='r', encoding='utf-8-sig') as infile:
            reader = csv.DictReader(infile)
            
            with open(arquivo_saida, mode='w', encoding='utf-8', newline='') as outfile:
                fieldnames = ['Name', 'Position', 'Overall', 'Team', 'ImageURL', 'Price']
                writer = csv.DictWriter(outfile, fieldnames=fieldnames)
                writer.writeheader()
                
                count = 0
                for row in reader:
                    # Filtro de Liga
                    if row.get('League') in LIGAS_FEMININAS: continue
                        
                    try:
                        ovr = int(row['OVR'])
                        price = int((ovr * 100000) * (ovr / 45))
                        
                        writer.writerow({
                            'Name': row['Name'],
                            'Position': row['Position'],
                            'Overall': ovr,
                            'Team': row['Team'],
                            'ImageURL': gerar_foto_url(row.get('url', '')),
                            'Price': price
                        })
                        count += 1
                    except: continue

        print(f"✅ SUCESSO! Arquivo 'jogadores.csv' criado com {count} jogadores.")

    except Exception as e:
        print(f"❌ Erro: {e}")

if __name__ == "__main__":
    main()