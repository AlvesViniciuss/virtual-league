# Arquivo: core/management/commands/scrape_fifaindex.py
import time
import cloudscraper
from bs4 import BeautifulSoup
from django.core.management.base import BaseCommand
from django.core.files.base import ContentFile
from core.models import Player

class Command(BaseCommand):
    help = 'Coleta dados do FIFA Index (Corrigido OVR)'

    def handle(self, *args, **kwargs):
        self.stdout.write("🕵️ Iniciando coleta blindada no FIFA Index...")

        scraper = cloudscraper.create_scraper(browser='chrome')

        # Pode aumentar o range se quiser mais páginas (ex: range(1, 10))
        for page in range(1, 6): 
            url = f"https://www.fifaindex.com/players/?page={page}"
            self.stdout.write(f"📄 Lendo página {page}...")
            
            try:
                response = scraper.get(url)
                if response.status_code != 200:
                    print(f"❌ Erro {response.status_code}")
                    continue

                soup = BeautifulSoup(response.content, 'html.parser')
                rows = soup.select('table.table-players tbody tr')

                if not rows:
                    print("⚠️ Nenhuma tabela encontrada.")
                    continue

                count = 0
                for row in rows:
                    try:
                        # 1. Nome
                        name_tag = row.select_one('td[data-title="Name"] a')
                        if not name_tag: continue
                        full_name = name_tag.text.strip()

                        # Verifica se já existe para não duplicar
                        if Player.objects.filter(name=full_name).exists():
                            continue

                        # 2. Overall (A CORREÇÃO ESTÁ AQUI)
                        # O site usa "OVR / POT". Pegamos o primeiro span (OVR atual)
                        ovr_tag = row.select_one('td[data-title="OVR / POT"] span')
                        if ovr_tag:
                            ovr = int(ovr_tag.text.strip())
                        else:
                            # Tenta seletor alternativo caso mude
                            ovr = 75 
                        
                        # Se por acaso pegou um OVR baixo demais por erro, ignora
                        if ovr < 50: ovr = 75

                        # 3. Posição
                        pos_tag = row.select_one('td[data-title="Positions"] a span')
                        raw_pos = pos_tag.text.strip() if pos_tag else 'CM'

                        # 4. Time
                        team_tag = row.select_one('td[data-title="Team"] a')
                        team_name = team_tag.get('title') if team_tag else "Free Agent"

                        # 5. Imagem
                        img_url = None
                        img_tag = row.select_one('td[data-title="Name"] img')
                        if img_tag:
                            src = img_tag.get('src')
                            if src.startswith('/'):
                                img_url = f"https://www.fifaindex.com{src}"
                            else:
                                img_url = src
                            # Pega alta resolução
                            img_url = img_url.replace('50.png', '120.png')

                        # Mapeamento
                        pos_map = {
                            'GK': 'GK', 
                            'CB': 'DEF', 'LB': 'DEF', 'RB': 'DEF', 'LWB': 'DEF', 'RWB': 'DEF',
                            'CDM': 'MID', 'CM': 'MID', 'CAM': 'MID', 'LM': 'MID', 'RM': 'MID',
                            'LW': 'FWD', 'RW': 'FWD', 'CF': 'FWD', 'ST': 'FWD'
                        }
                        final_pos = pos_map.get(raw_pos, 'MID')

                        # Baixar Imagem
                        img_content = None
                        img_name = f"{full_name.lower().replace(' ', '_')}.png"
                        if img_url:
                            try:
                                img_resp = scraper.get(img_url, timeout=5)
                                if img_resp.status_code == 200:
                                    img_content = ContentFile(img_resp.content)
                            except:
                                pass

                        # Preço
                        price = int((ovr * 100000) * (ovr / 48))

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
                        
                        count += 1
                        print(f"✅ {full_name} ({ovr}) - {team_name}", end='\r')

                    except Exception as e:
                        continue
                
                print(f"\n✅ Página {page} concluída: {count} jogadores.")
                time.sleep(2)

            except Exception as e:
                print(f"Erro: {e}")

        self.stdout.write(self.style.SUCCESS('🚀 Coleta concluída!'))