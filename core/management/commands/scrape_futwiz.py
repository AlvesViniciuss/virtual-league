# Arquivo: core/management/commands/scrape_futwiz.py
import time
import cloudscraper
from bs4 import BeautifulSoup
from django.core.management.base import BaseCommand
from django.core.files.base import ContentFile
from core.models import Player
import re

class Command(BaseCommand):
    help = 'Baixa jogadores do FC 25 via FUTWIZ (Apenas Homens)'

    def handle(self, *args, **kwargs):
        self.stdout.write("🕵️ Iniciando coleta no FUTWIZ (Filtro: Masculino)...")

        scraper = cloudscraper.create_scraper(browser='chrome')
        
        # URL Mágica: Já com filtro de gênero (gender[]=male)
        BASE_URL = "https://www.futwiz.com/en/fc25/players?gender[]=male&page="
        
        total_importados = 0
        pagina = 0 # Futwiz começa na página 0
        
        # Expressão regular para pegar o ID do jogador no link
        # Ex: /en/fc25/player/kylian-mbappe/12345 -> Pega 12345
        id_pattern = re.compile(r'/(\d+)$')

        while True:
            url = f"{BASE_URL}{pagina}"
            print(f"⏳ Lendo página {pagina} (Total: {total_importados})...", end='\r')
            
            try:
                response = scraper.get(url)
                
                if response.status_code != 200:
                    self.stdout.write(f"\n❌ Erro {response.status_code}. Tentando novamente em 5s...")
                    time.sleep(5)
                    continue

                soup = BeautifulSoup(response.content, 'html.parser')
                
                # O Futwiz exibe os jogadores em links com a classe .latest-player-card
                cards = soup.select('a.latest-player-card')

                if not cards:
                    self.stdout.write(self.style.SUCCESS(f"\n✅ Fim da lista ou bloqueio na página {pagina}."))
                    break

                count_pagina = 0
                for card in cards:
                    try:
                        # 1. Extração de Dados do Card
                        
                        # Nome
                        name_div = card.select_one('.latest-player-card-name')
                        full_name = name_div.text.strip() if name_div else "Desconhecido"

                        # Evita duplicidade
                        if Player.objects.filter(name=full_name).exists():
                            continue

                        # Overall
                        rating_div = card.select_one('.latest-player-card-rating')
                        ovr = int(rating_div.text.strip()) if rating_div else 60

                        # Se for carta especial muito alta (ex: 99), limitamos ou aceitamos
                        # No início do jogo, vamos focar na base ouro/prata
                        if ovr < 50: continue

                        # Posição
                        pos_div = card.select_one('.latest-player-card-position')
                        raw_pos = pos_div.text.strip() if pos_div else 'CM'

                        # Time (O Futwiz não mostra o nome do time texto fácil no card, 
                        # mas podemos tentar pegar pelo alt da imagem do clube se existir)
                        # Se não achar, definimos um padrão e você edita depois, ou tentamos extrair.
                        # O Futwiz é chato com times no card. Vamos tentar pegar do link detalhe se precisar, 
                        # mas para ser rápido, vamos pegar "Free Agent" ou tentar parsear a imagem.
                        # SOLUÇÃO RÁPIDA: Definir "Unknown" e focar nos stats, 
                        # ou fazer uma request extra (lento). 
                        # Vamos tentar pegar o alt da imagem do clube:
                        team_img = card.select_one('.latest-player-card-club img')
                        team_name = "Free Agent"
                        if team_img:
                            # Tenta limpar o caminho da imagem para achar o time, mas é difícil.
                            # Vamos deixar genérico por enquanto para não travar o script.
                            team_name = "Verificar Time" 

                        # ID e Foto
                        # Link do card: /en/fc25/player/nome-do-cara/ID
                        href = card.get('href')
                        match = id_pattern.search(href)
                        
                        img_url = None
                        if match:
                            player_id = match.group(1)
                            # URL Padrão das faces no Futwiz/EA
                            img_url = f"https://cdn.futwiz.com/assets/img/fc25/faces/{player_id}.png"

                        # Mapeamento
                        pos_map = {
                            'GK': 'GK', 'CB': 'DEF', 'LB': 'DEF', 'RB': 'DEF', 'LWB': 'DEF', 'RWB': 'DEF',
                            'CDM': 'MID', 'CM': 'MID', 'CAM': 'MID', 'LM': 'MID', 'RM': 'MID',
                            'LW': 'FWD', 'RW': 'FWD', 'CF': 'FWD', 'ST': 'FWD', 'SS': 'FWD'
                        }
                        final_pos = pos_map.get(raw_pos, 'MID')

                        # Preço
                        price = int((ovr * 100000) * (ovr / 45))

                        # Salvar Jogador
                        player = Player(
                            name=full_name,
                            position=final_pos,
                            overall=ovr,
                            real_team=team_name, # Futwiz dificulta pegar o time na lista rápida
                            base_price=price,
                            salary=price/100
                        )

                        # Baixar Imagem
                        if img_url:
                            try:
                                r = scraper.get(img_url, timeout=2)
                                if r.status_code == 200:
                                    img_name = f"{full_name.lower().replace(' ', '_')}.png"
                                    player.image.save(img_name, ContentFile(r.content), save=False)
                            except: pass

                        player.save()
                        total_importados += 1
                        count_pagina += 1
                        print(f"📦 {full_name} ({ovr}) importado...", end='\r')

                    except Exception:
                        continue
                
                print(f"✅ Pág {pagina}: +{count_pagina} jogadores (Total: {total_importados})      ")
                pagina += 1
                time.sleep(2) # Respeita o servidor

            except Exception as e:
                self.stdout.write(self.style.ERROR(f"\n❌ Erro: {e}"))
                break
        
        self.stdout.write(self.style.SUCCESS(f'\n🏆 Coleta FUTWIZ Finalizada! {total_importados} jogadores homens.'))