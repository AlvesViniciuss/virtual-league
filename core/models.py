# Arquivo: core/models.py
from django.db import models
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from decimal import Decimal
from django.utils import timezone
from django.db.models import F
import random
from django.db.models import Sum

class Season(models.Model):
    name = models.CharField(max_length=100)
    is_active = models.BooleanField(default=True)
    
    initial_transfer_budget = models.DecimalField(max_digits=15, decimal_places=2, default=400000000)
    initial_wage_budget = models.DecimalField(max_digits=15, decimal_places=2, default=100000000)

    # --- CONFIGURAÇÃO DE DATAS (O CONTROLE DO ADMIN) ---
    
    # Leilão Inicial (Compra do Sistema)
    auction_start = models.DateTimeField(null=True, blank=True, verbose_name="Início do Leilão")
    auction_end = models.DateTimeField(null=True, blank=True, verbose_name="Fim do Leilão")

    # Janela de Transferências (Negociação entre Players)
    transfer_window_start = models.DateTimeField(null=True, blank=True, verbose_name="Abertura da Janela")
    transfer_window_end = models.DateTimeField(null=True, blank=True, verbose_name="Fechamento da Janela")

    def __str__(self):
        return self.name

    # --- MÉTODOS MÁGICOS PARA O SISTEMA SABER O STATUS ---

    @property
    def is_auction_open(self):
        """Retorna True se estamos no horário do Leilão"""
        now = timezone.now()
        if self.auction_start and self.auction_end:
            return self.auction_start <= now <= self.auction_end
        return False

    @property
    def is_transfer_window_open(self):
        """Retorna True se a Janela de Transferências está aberta"""
        now = timezone.now()
        if self.transfer_window_start and self.transfer_window_end:
            return self.transfer_window_start <= now <= self.transfer_window_end
        return False

class Player(models.Model):
    POSITIONS = [
        # Defesa
        ('GL', 'Goleiro'),
        ('ZG', 'Zagueiro'),
        ('LD', 'Lateral Direito'),
        ('LE', 'Lateral Esquerdo'),
        ('ADD', 'Ala Direito'),    # Wing Back (RWB)
        ('ADE', 'Ala Esquerdo'),   # Wing Back (LWB)
        
        # Meio-Campo
        ('VOL', 'Volante'),        # CDM
        ('MC', 'Meia Central'),    # CM
        ('MD', 'Meia Direita'),    # RM
        ('ME', 'Meia Esquerda'),   # LM
        ('MEI', 'Meia Armador'),   # CAM
        
        # Ataque
        ('PD', 'Ponta Direita'),   # RW
        ('PE', 'Ponta Esquerda'),  # LW
        ('SA', 'Segundo Atacante'),# CF
        ('ATA', 'Centroavante'),   # ST
    ]

    ORIGIN_CHOICES = [
        ('SYSTEM', 'Leilão (Sistema)'),
        ('FREE', 'Free Agent (Demitido)'),
    ]

    name = models.CharField(max_length=100)
    position = models.CharField(max_length=3, choices=POSITIONS)
    overall = models.IntegerField()
    photo_url = models.URLField(blank=True, null=True)
    salary = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    real_team = models.CharField(max_length=100)
    base_price = models.DecimalField(max_digits=15, decimal_places=2, blank=True)
    image = models.ImageField(upload_to='players/', null=True, blank=True)
    
    # Controle de Origem e Mercado Livre
    origin = models.CharField(max_length=10, choices=ORIGIN_CHOICES, default='SYSTEM')
    is_free_agent = models.BooleanField(default=False, verbose_name="Livre no Mercado")

    # --- MÉTODOS DE CÁLCULO ---

    def calculate_price(self):
        """Calcula o valor de mercado baseado no Overall (Curva Exponencial)"""
        # 1. Base mínima para bagres (< 50)
        if self.overall < 50:
            return Decimal(50000)

        # 2. Fórmula Exponencial
        base_factor = self.overall - 50
        if base_factor < 0: base_factor = 1
        
        price = Decimal(base_factor ** 6) * Decimal('0.04')
        
        # 3. Arredondamento Inteligente
        if price > 100000000: # > 100M
            price = round(price / 1000000) * 1000000
        elif price > 10000000: # > 10M
            price = round(price / 500000) * 500000
        elif price > 1000000: # > 1M
            price = round(price / 100000) * 100000
        else:
            price = round(price / 10000) * 10000
            
        return Decimal(price)

    def save(self, *args, **kwargs):
        # Calcula o preço base automaticamente ao salvar, se não tiver
        if not self.base_price: 
            self.base_price = self.calculate_price()
        super().save(*args, **kwargs)
    
    @property
    def min_salary_request(self):
        """Calcula quanto o jogador 'pede' de salário mínimo."""
        base = Decimal(2000)
        if self.overall <= 50:
            return base
            
        multiplier = Decimal(self.overall - 50)
        calculated = base * (multiplier ** 2) / 4 
        return calculated if calculated > 2000 else base

    @property
    def release_clause(self):
        """Calcula a multa rescisória."""
        # Se for Free Agent (sem contrato), multa é zero
        if self.is_free_agent:
            return Decimal(0)
        
        # Tenta pegar do contrato ativo
        try:
            # O 'hasattr' verifica se existe a relação OneToOne ou ForeignKey reversa chamada 'contract'
            if hasattr(self, 'contract'):
                return self.contract.salary * 50
        except Exception:
            pass # Se der erro, cai no fallback abaixo
            
        # Fallback de segurança (Valor de Mercado + 40%)
        return self.calculate_price() * Decimal('1.4')

    # CORREÇÃO: Unificamos os dois __str__ em um só bem completo
    def __str__(self):
        return f"{self.name} ({self.position}) - OVR: {self.overall}"

# Arquivo: core/models.py (Apenas a classe Team atualizada)

class Team(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    season = models.ForeignKey(Season, on_delete=models.CASCADE)
    name = models.CharField(max_length=100)
    badge = models.ImageField(upload_to='badges/', blank=True, null=True)
    
    
    # Orçamentos no Banco de Dados
    transfer_budget = models.DecimalField(max_digits=15, decimal_places=2, default=0)
    transfer_blocked = models.DecimalField(max_digits=15, decimal_places=2, default=0) # Bloqueio manual
    wage_budget = models.DecimalField(max_digits=15, decimal_places=2, default=0)
    prize_money = models.DecimalField(max_digits=15, decimal_places=2, default=0)
    spent_money = models.DecimalField(max_digits=15, decimal_places=2, default=0)

    # --- LÓGICA DO CAIXA (TRANSFER) ---
    @property
    def transfer_available(self):
            # A. Pega o Orçamento da Temporada
            current_season = Season.objects.filter(is_active=True).first()
            base = current_season.initial_transfer_budget if current_season else Decimal('0')

            # B. Soma Ganhos e Subtrai Gastos Definitivos
            total = base + self.prize_money - self.spent_money

            # C. SUBTRAI O BLOQUEADO (Lances em Aberto)
            # Importamos aqui dentro para evitar "Circular Import"
            from .models import Auction 
            
            # Procura leilões ABERTOS onde EU sou o ganhador atual
            active_bids_total = Auction.objects.filter(
                status='OPEN', 
                current_winner=self
            ).aggregate(Sum('current_highest_bid'))['current_highest_bid__sum'] or Decimal('0')

            # Subtrai do total
            return total - active_bids_total
    
    # --- LÓGICA DO SALÁRIO (WAGE) ---
    @property
    def current_wage_bill(self):
        """Soma dos salários dos jogadores JÁ CONTRATADOS"""
        total = sum(c.salary for c in self.squad.all())
        return Decimal(total)

    @property
    def wage_blocked_by_bids(self):
        """
        Calcula dinamicamente quanto de salário está 'comprometido' em leilões
        que o time está vencendo no momento.
        """
        blocked = 0
        # Pega leilões abertos onde este time é o atual vencedor
        # (O Django cria automaticamente 'auction_set' pois Auction tem FK para Team)
        winning_auctions = self.auction_set.filter(status='OPEN')
        
        for auction in winning_auctions:
            # Precisamos descobrir qual foi o salário proposto no lance vencedor
            # Buscamos o bid deste time com o valor do lance atual
            winning_bid = auction.bids.filter(team=self, amount=auction.current_highest_bid).first()
            if winning_bid:
                blocked += winning_bid.proposed_salary
        
        return Decimal(blocked)

    @property
    def wage_available(self):
        # Teto Total - Salários Contratados - Salários Comprometidos em Lances
        return self.wage_budget - self.current_wage_bill - self.wage_blocked_by_bids

    def __str__(self):
        return self.name

class Contract(models.Model):
    player = models.OneToOneField(Player, on_delete=models.CASCADE)
    team = models.ForeignKey(Team, on_delete=models.CASCADE, related_name='squad')
    acquired_price = models.DecimalField(max_digits=15, decimal_places=2)
    acquired_date = models.DateTimeField(auto_now_add=True)
    
    # --- SALÁRIO E MULTA ---
    salary = models.DecimalField(max_digits=15, decimal_places=2, default=0)
    release_clause = models.DecimalField(max_digits=15, decimal_places=2, default=0)

    def save(self, *args, **kwargs):
        # 1. Se não definir salário, define o MÍNIMO baseado no Overall
        if not self.salary or self.salary == 0:
            # Regra: Salário base é 0.5% do valor de mercado do jogador
            base_val = self.player.calculate_price()
            self.salary = base_val * Decimal(0.005) 
        
        # 2. A MÁGICA: Multa é sempre 100x o Salário (Regra de Ouro)
        # Quer multa alta? Pague salário alto.
        self.release_clause = self.salary * 50

        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.player.name} no {self.team.name}"

class Auction(models.Model):
    STATUS_CHOICES = [('OPEN', 'Aberto'), ('FINISHED', 'Finalizado'), ('CANCELLED', 'Cancelado')]
    player = models.ForeignKey(Player, on_delete=models.CASCADE)
    season = models.ForeignKey(Season, on_delete=models.CASCADE)
    ends_at = models.DateTimeField()
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default='OPEN')
    current_highest_bid = models.DecimalField(max_digits=15, decimal_places=2, default=0)
    current_winner = models.ForeignKey(Team, on_delete=models.SET_NULL, null=True, blank=True)

    # Arquivo: core/models.py (Dentro da classe Auction)

    def finish(self):
        if self.status != 'OPEN': return "Já finalizado."
        if not self.current_winner:
            self.status = 'FINISHED'
            self.save()
            return "Sem lances."

        winner = self.current_winner
        price = self.current_highest_bid
        
        # Buscamos o maior lance feito pelo time vencedor neste leilão.
        # Isso garante que pegamos a proposta com o salário correto.
        winning_bid = self.bids.filter(team=winner).order_by('-amount').first()
        
        # Se achou o lance, usa o salário proposto. 
        # Se der erro (muito raro), usa o cálculo de segurança (0.5% do preço).
        if winning_bid and winning_bid.proposed_salary > 0:
            final_salary = winning_bid.proposed_salary
        else:
            final_salary = price * Decimal(0.005)

        # Cria o contrato honrando o salário da proposta
        contract = Contract.objects.create(
            player=self.player,
            team=winner,
            acquired_price=price,
            salary=final_salary 
            # O save() do Contract vai calcular a Multa (x20) baseado nesse salário
        )

        # Debita do Caixa
        winner.transfer_budget -= price
        winner.transfer_blocked -= price
        winner.save()

        self.status = 'FINISHED'
        self.save()
        return f"Vendido para {winner.name}. Salário: {final_salary}"

# Arquivo: core/models.py (Apenas a classe Bid)

class Bid(models.Model):
    auction = models.ForeignKey(Auction, on_delete=models.CASCADE, related_name='bids')
    team = models.ForeignKey(Team, on_delete=models.CASCADE)
    amount = models.DecimalField(max_digits=15, decimal_places=2, help_text="Valor da Transferência")
    proposed_salary = models.DecimalField(max_digits=15, decimal_places=2, default=0, help_text="Salário Proposto")
    timestamp = models.DateTimeField(auto_now_add=True)

    def save(self, *args, **kwargs):
        # Recarrega os dados do time para garantir que o saldo está atualizado
        self.team.refresh_from_db()
        
        # 1. Validação do CAIXA (Transfer Budget)
        if self.team.transfer_available < self.amount:
            raise ValidationError(f"Caixa insuficiente. Você tem apenas $ {self.team.transfer_available:,.2f}")
        
        # 2. Validação do SALÁRIO (Wage Budget) - AQUI ESTÁ A CORREÇÃO CRÍTICA
        if self.team.wage_available < self.proposed_salary:
             raise ValidationError(f"Teto Salarial estourado! Disponível: $ {self.team.wage_available:,.2f} | Proposto: $ {self.proposed_salary:,.2f}")

        # 3. Validação de LANCE MÍNIMO
        if self.amount <= self.auction.current_highest_bid:
            raise ValidationError("O lance deve ser maior que o atual.")
            
        super().save(*args, **kwargs)


class TransferOffer(models.Model):
    STATUS_CHOICES = [
        ('PENDING', 'Pendente'),
        ('ACCEPTED', 'Aceita'),
        ('REJECTED', 'Recusada'),
        ('COUNTER', 'Contra-proposta'),
    ]

    player = models.ForeignKey(Player, on_delete=models.CASCADE, related_name='offers')
    buyer_team = models.ForeignKey('Team', on_delete=models.CASCADE, related_name='buying_offers') # Quem quer comprar
    seller_team = models.ForeignKey('Team', on_delete=models.CASCADE, related_name='selling_offers', null=True, blank=True) # Quem vende (Null se for Free Agent)
    proposed_salary = models.DecimalField(max_digits=10, decimal_places=2, default=0)

    value = models.DecimalField(max_digits=12, decimal_places=2) # Valor oferecido
    created_at = models.DateTimeField(auto_now_add=True)
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default='PENDING')

    def __str__(self):
        return f"{self.buyer_team} quer {self.player} por {self.value}"
    
    # --- NOVA CLASSE: SISTEMA DE MENSAGENS ---
class Message(models.Model):
    team = models.ForeignKey(Team, on_delete=models.CASCADE, related_name='messages') # Quem recebe
    title = models.CharField(max_length=200)
    content = models.TextField()
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    
    # Tipo da mensagem para colocar ícones diferentes (Ex: Transferência, Finanças, Sistema)
    TYPE_CHOICES = [
        ('TRANSFER', 'Transferência'),
        ('FINANCE', 'Financeiro'),
        ('SYSTEM', 'Sistema'),
    ]
    msg_type = models.CharField(max_length=10, choices=TYPE_CHOICES, default='SYSTEM')

    def __str__(self):
        return f"{self.title} - {self.team}"
    
    # Arquivo: core/models.py
from django.db import models
from django.db.models import Q
from decimal import Decimal

# ... (Mantenha seus models anteriores: Team, Player, Contract, Season) ...

class Championship(models.Model):
    name = models.CharField(max_length=100)
    season = models.ForeignKey(Season, on_delete=models.CASCADE)
    # NOVO CAMPO: Lista de times participantes
    teams = models.ManyToManyField(Team, related_name='championships', blank=True, verbose_name="Times Participantes")
    
    prize_per_win = models.DecimalField(max_digits=15, decimal_places=2, default=1000000)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.name

    # --- ALGORITMO DE SORTEIO DE JOGOS (ROUND ROBIN) ---
    def generate_fixture(self):
        """
        Gera automaticamente todas as partidas (Ida e Volta) 
        para os times selecionados neste campeonato.
        """
        # 1. Pega os times e mistura aleatoriamente
        teams_list = list(self.teams.all())
        random.shuffle(teams_list) 
        
        num_teams = len(teams_list)
        
        # Validação básica
        if num_teams < 2:
            return "Erro: Selecione pelo menos 2 times para gerar a tabela."
        
        # Se já existirem jogos, não gera de novo para não duplicar
        if Match.objects.filter(championship=self).exists():
            return "Erro: A tabela já foi gerada para este campeonato."

        # Se o número de times for ímpar, adiciona um time "Fantasma" (Bye)
        if num_teams % 2 != 0:
            teams_list.append(None)
            num_teams += 1

        # Lógica do Round Robin (Algoritmo do Círculo)
        # Dividimos a lista em 2 metades
        half = num_teams // 2
        rounds_count = num_teams - 1 # Num de rodadas por turno

        matches_created = 0

        # --- PRIMEIRO TURNO (IDA) ---
        for round_idx in range(rounds_count):
            round_num = round_idx + 1
            
            # Pega as duas metades da lista atual
            home_group = teams_list[:half]
            away_group = teams_list[half:][::-1] # Inverte a segunda metade

            # Pareia os times (Time A vs Time B)
            for i in range(half):
                t1 = home_group[i]
                t2 = away_group[i]

                # Se nenhum dos times for "Fantasma" (None)
                if t1 and t2:
                    # Cria a partida no banco
                    Match.objects.create(
                        championship=self,
                        round_number=round_num,
                        home_team=t1,
                        away_team=t2,
                        status='SCHEDULED'
                    )
                    matches_created += 1

            # Rotaciona a lista para a próxima rodada (Mantém o primeiro fixo e gira o resto)
            # Ex: [0, 1, 2, 3] -> [0, 3, 1, 2]
            teams_list = [teams_list[0]] + [teams_list[-1]] + teams_list[1:-1]

        # --- SEGUNDO TURNO (VOLTA) ---
        # A lógica é simples: Copiamos os jogos da ida, invertendo o mando e somando as rodadas
        first_turn_matches = Match.objects.filter(championship=self)
        
        for match in first_turn_matches:
            Match.objects.create(
                championship=self,
                round_number=match.round_number + rounds_count, # Ex: Rodada 1 vira Rodada 20
                home_team=match.away_team, # Inverte mando
                away_team=match.home_team, # Inverte mando
                status='SCHEDULED'
            )
            matches_created += 1

        return f"Sucesso! Tabela gerada com {matches_created} partidas ({rounds_count * 2} rodadas)."

class Match(models.Model):
    STATUS_CHOICES = [
        ('SCHEDULED', 'Agendado'),
        ('WAITING', 'Aguardando Confirmação (1/2)'),
        ('CONFLICT', 'Divergência de Resultados ⚠️'),
        ('FINISHED', 'Finalizado'),
    ]

    championship = models.ForeignKey(Championship, on_delete=models.CASCADE, null=True)
    round_number = models.IntegerField(verbose_name="Rodada", null=True)
    
    home_team = models.ForeignKey(Team, related_name='home_matches', on_delete=models.CASCADE)
    away_team = models.ForeignKey(Team, related_name='away_matches', on_delete=models.CASCADE)
    
    # Placar Oficial (Só preenchido quando FINALIZADO)
    home_score = models.IntegerField(null=True, blank=True)
    away_score = models.IntegerField(null=True, blank=True)
    
    # Submissões dos Managers (Escondidas até validar)
    # Formato: "Gols Mandante - Gols Visitante"
    # Ex: Home Manager diz que foi 2-1 (home_submit_h=2, home_submit_a=1)
    home_mgr_submission_h = models.IntegerField(null=True, blank=True) # O que o mandante disse que ele fez
    home_mgr_submission_a = models.IntegerField(null=True, blank=True) # O que o mandante disse que o rival fez
    
    away_mgr_submission_h = models.IntegerField(null=True, blank=True) # O que o visitante disse que o mandante fez
    away_mgr_submission_a = models.IntegerField(null=True, blank=True) # O que o visitante disse que ele fez
    
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='SCHEDULED')
    date_played = models.DateTimeField(null=True, blank=True)

    def check_consensus(self):
        """Verifica se os dois managers enviaram resultados iguais"""
        # Se algum dos dois ainda não mandou, fica aguardando
        if (self.home_mgr_submission_h is None) or (self.away_mgr_submission_h is None):
            self.status = 'WAITING'
            self.save()
            return False

        # Comparação
        # O Mandante disse: H x A
        # O Visitante disse: H x A
        if (self.home_mgr_submission_h == self.away_mgr_submission_h) and \
           (self.home_mgr_submission_a == self.away_mgr_submission_a):
            
            # SUCESSO! Resultados batem.
            self.home_score = self.home_mgr_submission_h
            self.away_score = self.home_mgr_submission_a
            self.status = 'FINISHED'
            self.save()
            
            # Processa Pagamento e Tabela
            self.process_post_match()
            return True
        
        else:
            # DIVERGÊNCIA
            self.status = 'CONFLICT'
            self.save()
            return False

    def process_post_match(self):
            """Atualiza tabela e paga premiação"""
            # 1. Atualizar Tabela
            update_table(self.championship)
            
            # 2. Pagar Premiação
            prize = self.championship.prize_per_win
            
            if self.home_score > self.away_score:
                # Adiciona no campo 'prize_money', não na propriedade calculada
                self.home_team.prize_money += prize 
                self.home_team.save()
                
            elif self.away_score > self.home_score:
                self.away_team.prize_money += prize
                self.away_team.save()

    def __str__(self):
        return f"R{self.round_number}: {self.home_team} vs {self.away_team}"

class Standing(models.Model):
    championship = models.ForeignKey(Championship, on_delete=models.CASCADE)
    team = models.ForeignKey(Team, on_delete=models.CASCADE)
    points = models.IntegerField(default=0)
    played = models.IntegerField(default=0)
    won = models.IntegerField(default=0)
    drawn = models.IntegerField(default=0)
    lost = models.IntegerField(default=0)
    goals_for = models.IntegerField(default=0)
    goals_against = models.IntegerField(default=0)
    goal_diff = models.IntegerField(default=0)

    class Meta:
        ordering = ['-points', '-won', '-goal_diff', '-goals_for']

# --- FUNÇÃO AUXILIAR PARA RECALCULAR TABELA ---
def update_table(championship):
    # Pega todos os times do campeonato (baseado nos jogos)
    # Limpa tabela atual (ou zera valores)
    Standing.objects.filter(championship=championship).delete()
    
    # Identifica times únicos
    team_ids = set(Match.objects.filter(championship=championship).values_list('home_team', flat=True))
    team_ids.update(Match.objects.filter(championship=championship).values_list('away_team', flat=True))
    
    for team_id in team_ids:
        team = Team.objects.get(id=team_id)
        stats = {
            'pts': 0, 'p': 0, 'w': 0, 'd': 0, 'l': 0, 'gf': 0, 'ga': 0
        }
        
        # Jogos em Casa
        for m in Match.objects.filter(championship=championship, home_team=team, status='FINISHED'):
            stats['p'] += 1
            stats['gf'] += m.home_score
            stats['ga'] += m.away_score
            if m.home_score > m.away_score:
                stats['pts'] += 3
                stats['w'] += 1
            elif m.home_score == m.away_score:
                stats['pts'] += 1
                stats['d'] += 1
            else:
                stats['l'] += 1
                
        # Jogos Fora
        for m in Match.objects.filter(championship=championship, away_team=team, status='FINISHED'):
            stats['p'] += 1
            stats['gf'] += m.away_score
            stats['ga'] += m.home_score
            if m.away_score > m.home_score:
                stats['pts'] += 3
                stats['w'] += 1
            elif m.away_score == m.home_score:
                stats['pts'] += 1
                stats['d'] += 1
            else:
                stats['l'] += 1
        
        Standing.objects.create(
            championship=championship,
            team=team,
            points=stats['pts'],
            played=stats['p'],
            won=stats['w'],
            drawn=stats['d'],
            lost=stats['l'],
            goals_for=stats['gf'],
            goals_against=stats['ga'],
            goal_diff=stats['gf'] - stats['ga']
        )