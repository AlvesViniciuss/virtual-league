# Arquivo: core/management/commands/scrape_sofifa.py
import time
import requests
from bs4 import BeautifulSoup
from django.core.management.base import BaseCommand
from django.core.files.base import ContentFile
from core.models import Player

class Command(BaseCommand):
    help = 'Coleta dados reais do SoFIFA.com (Web Scraping)'

    def handle(self, *args, **kwargs):
        self.stdout.write("🕵️ Iniciando espionagem no SoFIFA...")

        # URL de busca: Jogadores com Overall entre 80 e 99
        base_url = "https://sofifa.com/players?type=all&oa=80&hi=99&offset="
        
        # Cabeçalho OBRIGATÓRIO (sem isso o site bloqueia o robô)
        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36'
        }

        # Vamos pegar as 2 primeiras páginas (60 jogadores por página = 120 jogadores)
        # Se quiser mais, aumente o range(0, 120, 60)
        for offset in range(0, 120, 60):
            url = f"{base_url}{offset}"
            self.stdout.write(f"📄 Lendo página: {url}")
            
            try:
                response = requests.get(url, headers=headers, timeout=10)
                soup = BeautifulSoup(response.content, 'html.parser')
                
                # Encontra a tabela principal
                table = soup.find('table', class_='table-hover')
                tbody = table.find('tbody')
                rows = tbody.find_all('tr')

                for row in rows:
                    try:
                        # Seletores CSS específicos do SoFIFA (podem mudar no futuro)
                        tds = row.find_all('td')
                        
                        # 1. Foto e Nome
                        img_tag = tds[0].find('img')
                        name_link = tds[1].find('a')
                        
                        full_name = name_link.get('data-tooltip', name_link.text).strip()
                        
                        # Pegar URL da imagem de alta resolução
                        img_url = img_tag.get('data-src', img_tag.get('src'))
                        # Ajuste para pegar imagem maior (troca '60.png' por '120.png')
                        img_url = img_url.replace('60.png', '120.png')

                        # 2. Posição (Pega a primeira da lista)
                        pos_span = tds[1].find_all('span', class_='pos')[0]
                        position = pos_span.text.strip()

                        # 3. Overall
                        # O OVR geralmente está na coluna com data-col="oa"
                        ovr_td = row.find('td', {'data-col': 'oa'})
                        ovr = int(ovr_td.text.strip())

                        # 4. Time
                        # O time geralmente é um link na coluna seguinte com uma imagem
                        team_link = tds[5].find('a')
                        team_name = team_link.text.strip() if team_link else "Free Agent"

                        # 5. Evita duplicatas
                        if Player.objects.filter(name=full_name).exists():
                            print(f"⏩ {full_name} já existe.")
                            continue

                        print(f"✅ Processando: {full_name} ({ovr}) - {team_name}")

                        # 6. Mapeamento de Posições (PT/EN)
                        pos_map = {
                            'GK': 'GK', 'CB': 'DEF', 'LB': 'DEF', 'RB': 'DEF', 'LWB': 'DEF', 'RWB': 'DEF',
                            'CDM': 'MID', 'CM': 'MID', 'CAM': 'MID', 'LM': 'MID', 'RM': 'MID',
                            'LW': 'FWD', 'RW': 'FWD', 'CF': 'FWD', 'ST': 'FWD'
                        }
                        final_pos = pos_map.get(position, 'MID')

                        # 7. Download da Imagem
                        img_content = None
                        img_name = f"{full_name.lower().replace(' ', '_')}.png"
                        try:
                            img_resp = requests.get(img_url, headers=headers, timeout=5)
                            if img_resp.status_code == 200:
                                img_content = ContentFile(img_resp.content)
                        except:
                            pass

                        # 8. Criação
                        price = int((ovr * 100000) * (ovr / 45))
                        
                        player = Player(
                            name=full_name,
                            position=final_pos,
                            overall=ovr,
                            real_team=team_name,
                            base_price=price,
                            salary=price/100
                        )

                        if img_content:
                            player.image.save(img_name, img_content, save=True)
                        else:
                            player.save()

                    except Exception as e:
                        print(f"❌ Erro ao ler linha: {e}")
                        continue
                
                # Pausa ética para não derrubar o site (IMPORTANTE)
                time.sleep(2)

            except Exception as e:
                self.stdout.write(self.style.ERROR(f"Erro na conexão: {e}"))

        self.stdout.write(self.style.SUCCESS('🚀 Coleta do SoFIFA concluída!'))