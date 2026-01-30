# Arquivo: core/management/commands/import_players.py
import csv
import requests
import time
from django.core.management.base import BaseCommand
from django.core.files.base import ContentFile
from core.models import Player

class Command(BaseCommand):
    help = 'Importa jogadores do CSV limpo localmente'

    def handle(self, *args, **kwargs):
        self.stdout.write("⚽ Importando dados...")
        
        # Mapa de Posições
        pos_map = {
            'GK': 'GK',
            'CB': 'DEF', 'LB': 'DEF', 'RB': 'DEF', 'LWB': 'DEF', 'RWB': 'DEF',
            'CDM': 'MID', 'CM': 'MID', 'CAM': 'MID', 'LM': 'MID', 'RM': 'MID',
            'LW': 'FWD', 'RW': 'FWD', 'CF': 'FWD', 'ST': 'FWD', 'SS': 'FWD'
        }
        
        headers = {'User-Agent': 'Mozilla/5.0'}

        try:
            with open('jogadores.csv', encoding='utf-8') as file:
                reader = csv.DictReader(file)
                count = 0
                for row in reader:
                    if Player.objects.filter(name=row['Name']).exists():
                        continue
                        
                    final_pos = pos_map.get(row['Position'], 'MID')
                    price = int(row['Price'])
                    
                    player = Player(
                        name=row['Name'],
                        position=final_pos,
                        overall=int(row['Overall']),
                        real_team=row['Team'],
                        base_price=price,
                        salary=price/100
                    )
                    
                    # Baixar Foto (Rápido)
                    if row['ImageURL']:
                        try:
                            r = requests.get(row['ImageURL'], headers=headers, timeout=2)
                            if r.status_code == 200:
                                fname = f"{row['Name'].lower().replace(' ', '_')}.png"
                                player.image.save(fname, ContentFile(r.content), save=False)
                        except: pass
                    
                    player.save()
                    count += 1
                    print(f"Importado: {row['Name']}", end='\r')
                    
            self.stdout.write(self.style.SUCCESS(f"\n✅ Fim! {count} jogadores importados."))
            
        except FileNotFoundError:
            self.stdout.write(self.style.ERROR("Arquivo 'jogadores.csv' não encontrado."))