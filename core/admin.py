# Arquivo: core/admin.py
from django.contrib import admin
from .models import (
    Season, Player, Team, Contract, Auction, Bid, 
    Championship, Match, Standing # <--- Importamos os novos aqui
)

# --- JOGADORES ---
@admin.register(Player)
class PlayerAdmin(admin.ModelAdmin):
    list_display = ('name', 'position', 'overall', 'base_price', 'real_team')
    search_fields = ('name',)
    list_filter = ('position', 'overall')

# --- LEILÕES (SEU CÓDIGO ORIGINAL MANTIDO) ---
@admin.register(Auction)
class AuctionAdmin(admin.ModelAdmin):
    # Mantive 'ends_at' que é o nome correto no seu banco
    list_display = ('player', 'current_winner', 'current_highest_bid', 'status', 'ends_at')
    
    actions = ['close_auctions'] 

    @admin.action(description='Encerrar leilões selecionados (Bater o martelo)')
    def close_auctions(self, request, queryset):
        count = 0
        for auction in queryset:
            if auction.status == 'OPEN':
                msg = auction.finish()
                self.message_user(request, f"{auction.player.name}: {msg}")
                count += 1
        self.message_user(request, f"{count} leilões processados.")

# --- TIMES (MELHORADO) ---
@admin.register(Team)
class TeamAdmin(admin.ModelAdmin):
    # Mostra o dinheiro na lista para facilitar a gestão
    list_display = ('name', 'user', 'transfer_available', 'wage_available')
    search_fields = ('name', 'user__username')

# --- CONTRATOS (MELHORADO) ---
@admin.register(Contract)
class ContractAdmin(admin.ModelAdmin):
    list_display = ('player', 'team', 'salary')
    list_filter = ('team',)

# --- TEMPORADA (MELHORADO) ---
@admin.register(Season)
class SeasonAdmin(admin.ModelAdmin):
    list_display = ('__str__', 'is_active', 'is_auction_open')
    list_filter = ('is_active',)

# --- LANCES (MELHORADO) ---
@admin.register(Bid)
class BidAdmin(admin.ModelAdmin):
    list_display = ('auction', 'team', 'amount', 'timestamp')

# =========================================================
# NOVOS MODELOS (ADMINISTRAÇÃO DO CAMPEONATO)
# =========================================================

@admin.register(Championship)
class ChampionshipAdmin(admin.ModelAdmin):
    list_display = ('name', 'season', 'is_active', 'prize_per_win', 'count_matches')
    list_filter = ('is_active', 'season')
    
    # Campo para selecionar times (Melhor visualização)
    filter_horizontal = ('teams',) 
    
    # Adiciona a nossa ação customizada
    actions = ['generate_schedule']

    # Mostra quantos jogos já existem (Coluna extra na tabela)
    def count_matches(self, obj):
        return Match.objects.filter(championship=obj).count()
    count_matches.short_description = "Jogos Criados"

    # A Lógica do Botão
    @admin.action(description='🎲 Gerar Tabela de Jogos (Sorteio Automático)')
    def generate_schedule(self, request, queryset):
        for championship in queryset:
            # Chama a função que criamos no models.py
            msg = championship.generate_fixture()
            
            if "Erro" in msg:
                self.message_user(request, f"{championship.name}: {msg}", level='error')
            else:
                self.message_user(request, f"{championship.name}: {msg}", level='success')

@admin.register(Match)
class MatchAdmin(admin.ModelAdmin):
    list_display = ('__str__', 'championship', 'round_number', 'status', 'home_score', 'away_score')
    list_filter = ('championship', 'status', 'round_number')
    search_fields = ('home_team__name', 'away_team__name')
    
    # Organiza os campos no formulário para ficar limpo
    fieldsets = (
        ('Dados da Partida', {
            'fields': ('championship', 'round_number', 'home_team', 'away_team', 'date_played', 'status')
        }),
        ('Placar Oficial (Final)', {
            'fields': ('home_score', 'away_score')
        }),
        # Esconde a auditoria para não poluir, clica em "Show" para ver
        ('Submissões dos Managers (Auditoria)', {
            'fields': ('home_mgr_submission_h', 'home_mgr_submission_a', 'away_mgr_submission_h', 'away_mgr_submission_a'),
            'classes': ('collapse',), 
        }),
    )

@admin.register(Standing)
class StandingAdmin(admin.ModelAdmin):
    list_display = ('team', 'championship', 'points', 'played', 'won', 'drawn', 'lost', 'goal_diff')
    list_filter = ('championship',)
    ordering = ('-points', '-goal_diff')