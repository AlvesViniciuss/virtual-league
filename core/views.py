from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.utils import timezone
from datetime import timedelta
from decimal import Decimal
from django.db.models import F, Q
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db import transaction
from .models import Player, Season, Team, Auction, Bid, Contract, TransferOffer, Message
from django.contrib import messages
from django.shortcuts import redirect
from django.contrib.admin.views.decorators import staff_member_required

# ==================================================================================
# MERCADO (LEILÃO) - COM PAGINAÇÃO
# ==================================================================================
# No arquivo core/views.py

@login_required
def market_view(request):
    # 1. Verifica a Temporada Ativa
    current_season = Season.objects.filter(is_active=True).first()
    if not current_season:
        messages.error(request, "Nenhuma temporada ativa.")
        return redirect('home')

    # 2. BLOQUEIO DE SEGURANÇA (LEILÃO)
    if not current_season.is_auction_open:
        messages.warning(request, f"🔒 O Leilão está fechado no momento! (Abre em: {current_season.auction_start})")
        return redirect('my_team')
    
    # Base: Jogadores sem contrato
    players = Player.objects.filter(contract__isnull=True).order_by('-overall').prefetch_related('auction_set')

    # --- FILTROS ---
    name_query = request.GET.get('name')
    if name_query:
        players = players.filter(name__icontains=name_query)

    pos_query = request.GET.get('position')
    if pos_query and pos_query != "":
        players = players.filter(position=pos_query)

    # 1. Overall Mínimo e Máximo
    overall_min = request.GET.get('overall_min')
    overall_max = request.GET.get('overall_max') # <--- NOVO
    
    if overall_min:
        try: players = players.filter(overall__gte=int(overall_min))
        except ValueError: pass
        
    if overall_max: # <--- NOVO
        try: players = players.filter(overall__lte=int(overall_max))
        except ValueError: pass

    # 2. Preço Máximo
    price_max = request.GET.get('price_max') # <--- NOVO
    if price_max:
        try:
            # Filtramos pelo valor base. Nota: O preço de leilão começa na metade,
            # mas filtrar pelo valor base é a forma mais segura e rápida no banco.
            players = players.filter(base_price__lte=Decimal(price_max))
        except: pass

    # --- PAGINAÇÃO ---
    paginator = Paginator(players, 12) 
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)

    # --- EXIBIÇÃO ---
    for p in page_obj:
        active_auction = p.auction_set.filter(status='OPEN').first()
        if active_auction:
            p.display_price = active_auction.current_highest_bid
            p.has_active_bid = True
        else:
            p.display_price = (p.base_price if p.base_price else p.calculate_price()) * Decimal('0.5')
            p.has_active_bid = False

    # --- POSIÇÕES ---
    db_positions = Player.objects.order_by('position').values_list('position', flat=True).distinct()
    translate_map = {
            'GL': 'Goleiro',
            'ZG': 'Zagueiro',
            'LD': 'Lat. Direito',
            'LE': 'Lat. Esquerdo',
            'ADD': 'Ala Direito',   # Novo
            'ADE': 'Ala Esquerdo',  # Novo
            'VOL': 'Volante',
            'MC': 'Meia Central',
            'MD': 'Meia Direita',   # Novo
            'ME': 'Meia Esquerda',  # Novo
            'MEI': 'Meia Armador',
            'PE': 'Ponta Esquerda',
            'PD': 'Ponta Direita',
            'SA': '2º Atacante',
            'ATA': 'Centroavante'
    }
    positions_list = [(code, translate_map.get(code, code)) for code in db_positions if code]

    return render(request, 'core/market.html', {
        'players': page_obj,
        'season': current_season,
        'positions': positions_list, 
        'filters': request.GET
    })

@login_required
def transfer_market_view(request):
    current_season = Season.objects.filter(is_active=True).first()
    
    # BLOQUEIO DE SEGURANÇA (TRANSFERÊNCIAS)
    if not current_season or not current_season.is_transfer_window_open:
         messages.warning(request, "🔒 A Janela de Transferências está fechada!")
         return redirect('my_team')
    
    # Jogadores com contrato OU Free Agents
    players = Player.objects.filter(
        Q(contract__isnull=False) | Q(contract__isnull=True, origin='FREE')
    ).distinct().order_by('-overall')

    # --- FILTROS ---
    name_query = request.GET.get('name')
    if name_query:
        players = players.filter(name__icontains=name_query)

    pos_query = request.GET.get('position')
    if pos_query:
        players = players.filter(position=pos_query)

    # 1. Overall Mínimo e Máximo
    overall_min = request.GET.get('overall_min')
    overall_max = request.GET.get('overall_max') # <--- NOVO
    
    if overall_min:
        try: players = players.filter(overall__gte=int(overall_min))
        except ValueError: pass
        
    if overall_max: # <--- NOVO
        try: players = players.filter(overall__lte=int(overall_max))
        except ValueError: pass

    # 2. Preço Máximo
    price_max = request.GET.get('price_max') # <--- NOVO
    if price_max:
        try:
            players = players.filter(base_price__lte=Decimal(price_max))
        except: pass

    # --- POSIÇÕES ---
    db_positions = Player.objects.order_by('position').values_list('position', flat=True).distinct()
    translate_map = {
        'GL': 'Goleiro', 'ZG': 'Zagueiro', 'LD': 'Lateral Direito', 'LE': 'Lateral Esquerdo',
        'ADD': 'Ala Direito', 'ADE': 'Ala Esquerdo', 'VOL': 'Volante', 'MC': 'Meia Central',
        'GK': 'Goleiro', 'DEF': 'Defensor', 'MID': 'Meio-Campo', 'FWD': 'Atacante'
    }
    positions_list = [(code, translate_map.get(code, code)) for code in db_positions if code]

    return render(request, 'core/transfer_market.html', {
        'players': players,
        'filters': request.GET,
        'positions': positions_list
    })

# ==================================================================================
# DETALHES DO JOGADOR (DAR LANCE) - CORRIGIDO O ESTORNO
# ==================================================================================

@login_required
def player_detail_view(request, player_id):
    player = get_object_or_404(Player, id=player_id)
    user_team = Team.objects.filter(user=request.user).first()

    if not user_team:
        return redirect('my_team')

    market_value = player.base_price if player.base_price else player.calculate_price()
    
    # Garante/Cria o Leilão
    auction, created = Auction.objects.get_or_create(
        player=player,
        season=Season.objects.filter(is_active=True).first(),
        defaults={
            'ends_at': timezone.now() + timedelta(days=1), 
            'status': 'OPEN', 
            'current_highest_bid': market_value * Decimal('0.5')
        }
    )

    min_salary = player.min_salary_request

    if request.method == 'POST':
        try:
            amount = Decimal(request.POST.get('amount'))
            salary_offer = Decimal(request.POST.get('salary'))
        except:
            messages.error(request, "Valores inválidos.")
            return redirect('player_detail', player_id=player.id)

        # Atualiza dados do time para checar saldo
        user_team.refresh_from_db()

        # Lógica de Saldo Real: Se eu já sou o líder, meu dinheiro bloqueado conta como disponível para aumentar meu próprio lance
        saldo_real_disponivel = user_team.transfer_available
        if auction.current_winner == user_team:
            saldo_real_disponivel += auction.current_highest_bid

        # --- VALIDAÇÕES ---
        if amount <= auction.current_highest_bid:
            messages.error(request, f"O lance deve superar $ {auction.current_highest_bid:,.0f}")
        
        elif amount > saldo_real_disponivel:
            messages.error(request, f"Caixa insuficiente. Disponível (incluindo lances): $ {saldo_real_disponivel:,.0f}")
        
        elif salary_offer < min_salary:
            messages.error(request, f"O salário mínimo é $ {min_salary:,.0f}")

        elif salary_offer > user_team.wage_available:
            messages.error(request, f"Teto salarial insuficiente. Disponível: $ {user_team.wage_available:,.0f}")
            
        else:
            # =========================================================
            # CORREÇÃO CRÍTICA: TRANSAÇÃO E ESTORNO
            # =========================================================
            try:
                with transaction.atomic():
                    # 1. Recupera quem estava ganhando antes (para devolver o dinheiro)
                    previous_winner = auction.current_winner
                    previous_bid = auction.current_highest_bid

                    # 2. Se existia um outro ganhador, devolve o dinheiro dele
                    if previous_winner and previous_winner != user_team:
                        # Usamos F() ou update direto para evitar race conditions
                        Team.objects.filter(id=previous_winner.id).update(
                            transfer_blocked=F('transfer_blocked') - previous_bid
                        )
                        
                        # Avisa o coitado que perdeu o lance
                        Message.objects.create(
                            team=previous_winner,
                            title="⚠️ Lance Superado!",
                            content=f"Seu lance por {player.name} foi superado. O valor de $ {previous_bid:,.0f} foi desbloqueado e voltou ao seu caixa.",
                            msg_type='AUCTION'
                        )

                    # 3. Cobra o NOVO valor do usuário atual
                    # Se eu estava cobrindo meu próprio lance, a lógica é: (Bloqueado - Antigo + Novo)
                    if auction.current_winner == user_team:
                         Team.objects.filter(id=user_team.id).update(
                            transfer_blocked=F('transfer_blocked') - previous_bid + amount
                        )
                    else:
                        # Se sou um novo líder, apenas bloqueia o valor total
                        Team.objects.filter(id=user_team.id).update(
                            transfer_blocked=F('transfer_blocked') + amount
                        )

                    # 4. Registra o Lance e Atualiza o Leilão
                    Bid.objects.create(
                        auction=auction,
                        team=user_team,
                        amount=amount,
                        proposed_salary=salary_offer
                    )
                    
                    auction.current_highest_bid = amount
                    auction.current_winner = user_team
                    auction.save()
                    
                    messages.success(request, f"✅ Lance de $ {amount:,.0f} aceito! Você é o novo líder.")
            
            except Exception as e:
                messages.error(request, f"Erro ao processar lance: {e}")

            return redirect('player_detail', player_id=player.id)

    return render(request, 'core/player_detail.html', {
        'player': player,
        'auction': auction,
        'user_team': user_team,
        'min_salary': min_salary
    })

# ==================================================================================
# CRIAÇÃO DO TIME
# ==================================================================================
@login_required
def my_team_view(request):
    user_team = Team.objects.filter(user=request.user).first()
    
    if request.method == 'POST' and not user_team:
        team_name = request.POST.get('team_name')
        current_season = Season.objects.filter(is_active=True).first()
        
        if not current_season:
            messages.error(request, "Erro: Nenhuma temporada ativa.")
            return render(request, 'core/my_team.html', {'team': None})

        Team.objects.create(
            user=request.user,
            name=team_name,
            season=current_season,
            transfer_budget=current_season.initial_transfer_budget,
            wage_budget=current_season.initial_wage_budget
        )
        return redirect('my_team')

    return render(request, 'core/my_team.html', {'team': user_team})

# ==================================================================================
# GERENCIAR CONTRATO
# ==================================================================================
# Arquivo: core/views.py

@login_required
def manage_contract(request, player_id):
    # Garante que o usuário só mexa no próprio time
    team = get_object_or_404(Team, user=request.user)
    contract = get_object_or_404(Contract, team=team, player_id=player_id)
    
    # Salário Mínimo (Baseado no Overall)
    # Regra: Overall * 1000 (Ex: OVR 80 = $ 80.000)
    min_salary = contract.player.overall * 1000

    if request.method == 'POST':
        action = request.POST.get('action') # Verifica qual botão foi apertado

        # --- LÓGICA DE DISPENSA ---
        if action == 'release':
                    player = contract.player
                    player_name = player.name
                    
                    # 1. Marca como Agente Livre (Isso que faz ele aparecer na tela nova)
                    player.is_free_agent = True 
                    player.save()
                    
                    # 2. Deleta o contrato
                    contract.delete() 
                    
                    messages.success(request, f"O jogador {player_name} foi dispensado e agora é um Agente Livre no mercado.")
                    return redirect('my_team')

        # --- LÓGICA DE RENOVAÇÃO (SALVAR) ---
        else:
            try:
                new_salary = float(request.POST.get('new_salary'))
                
                # Validação: Não pode diminuir abaixo do mínimo do OVR
                if new_salary < min_salary:
                    messages.error(request, f"O salário mínimo para um jogador nível {contract.player.overall} é $ {min_salary:,.0f}.")
                else:
                    contract.salary = new_salary
                    contract.save() # O save() do model já recalcula a multa (50x)
                    messages.success(request, f"Contrato de {contract.player.name} renovado com sucesso!")
                    return redirect('my_team')
                    
            except ValueError:
                messages.error(request, "Valor inválido informado.")

    return render(request, 'core/manage_contract.html', {
        'contract': contract,
        'team': team,
        'min_salary': min_salary
    })

# ==================================================================================
# AJUSTAR ORÇAMENTO (CAIXA <-> SALÁRIO)
# ==================================================================================
@login_required
def adjust_budget_view(request):
    if request.method == 'POST':
        user_team = Team.objects.filter(user=request.user).first()
        if not user_team:
            return redirect('home')

        try:
            amount = Decimal(request.POST.get('amount'))
            operation = request.POST.get('operation')
        except:
            messages.error(request, "Valor inválido.")
            return redirect('my_team')

        if amount <= 0:
            messages.error(request, "O valor deve ser maior que zero.")
            return redirect('my_team')

        if operation == 'to_wage':
            if amount > user_team.transfer_available:
                messages.error(request, f"Saldo insuficiente no Caixa.")
            else:
                user_team.transfer_budget -= amount
                user_team.wage_budget += amount
                user_team.save()
                messages.success(request, f"Sucesso! $ {amount:,.0f} convertidos para Salário.")

        elif operation == 'to_transfer':
            if amount > user_team.wage_available:
                messages.error(request, f"Teto insuficiente.")
            else:
                user_team.wage_budget -= amount
                user_team.transfer_budget += amount
                user_team.save()
                messages.success(request, f"Sucesso! $ {amount:,.0f} convertidos para Transferência.")

    return redirect('my_team')

# ==================================================================================
# MERCADO DE TRANSFERÊNCIAS (Jogadores com contrato)
# ==================================================================================
@login_required
def transfer_market_view(request):
    players = Player.objects.filter(
        Q(contract__isnull=False) | Q(contract__isnull=True, origin='FREE')
    ).distinct().order_by('-overall')

    name_query = request.GET.get('name')
    if name_query:
        players = players.filter(name__icontains=name_query)

    pos_query = request.GET.get('position')
    if pos_query:
        players = players.filter(position=pos_query)

    overall_query = request.GET.get('overall_min')
    if overall_query:
        try:
            players = players.filter(overall__gte=int(overall_query))
        except ValueError:
            pass

    # Mapeamento para filtros
    db_positions = Player.objects.order_by('position').values_list('position', flat=True).distinct()
    translate_map = {
        'GL': 'Goleiro', 'ZG': 'Zagueiro', 'LD': 'Lateral Direito', 'LE': 'Lateral Esquerdo',
        'ADD': 'Ala Direito', 'ADE': 'Ala Esquerdo', 'VOL': 'Volante', 'MC': 'Meia Central',
        'GK': 'Goleiro', 'DEF': 'Defensor', 'MID': 'Meio-Campo', 'FWD': 'Atacante'
    }

    positions_list = []
    for code in db_positions:
        if code:
            label = translate_map.get(code, code)
            positions_list.append((code, label))

    return render(request, 'core/transfer_market.html', {
        'players': players,
        'filters': request.GET,
        'positions': positions_list
    })

# ==================================================================================
# FAZER PROPOSTA (Compra Direta)
# ==================================================================================
@login_required
def make_offer_view(request, player_id):
    player = get_object_or_404(Player, id=player_id)
    buyer_team = Team.objects.filter(user=request.user).first()
    
    if not buyer_team:
        return redirect('my_team')
    if hasattr(player, 'contract') and player.contract.team == buyer_team:
        messages.error(request, "Você não pode ofertar pelo seu jogador.")
        return redirect('my_team')

    min_salary_req = player.min_salary_request

    if request.method == 'POST':
        try:
            offer_value = Decimal(request.POST.get('offer_value'))
            new_salary = Decimal(request.POST.get('new_salary'))
        except:
            messages.error(request, "Valores inválidos.")
            return redirect('make_offer', player_id=player.id)

        if offer_value > buyer_team.transfer_available:
            messages.error(request, "Saldo de transferências insuficiente.")
            return redirect('make_offer', player_id=player.id)
            
        if new_salary > buyer_team.wage_available:
            messages.error(request, "Seu teto salarial não comporta esse salário.")
            return redirect('make_offer', player_id=player.id)

        if new_salary < min_salary_req:
             messages.error(request, f"O salário mínimo exigido é $ {min_salary_req:,.0f}")
             return redirect('make_offer', player_id=player.id)

        # COMPRA POR MULTA (Imediata)
        release_clause = player.release_clause
        if release_clause > 0 and offer_value >= release_clause:
            with transaction.atomic():
                # A. Tira do comprador
                buyer_team.transfer_budget -= offer_value
                buyer_team.save()
                
                # B. Paga vendedor
                if hasattr(player, 'contract'):
                    seller_team = player.contract.team
                    seller_team.transfer_budget += offer_value
                    seller_team.save()
                    
                    Message.objects.create(
                        team=seller_team,
                        title="🚨 CLÁUSULA PAGA: Jogador Perdido!",
                        content=f"O time {buyer_team.name} pagou a multa de $ {offer_value:,.0f} e levou {player.name}.",
                        msg_type='TRANSFER'
                    )

                    contract = player.contract
                    contract.team = buyer_team
                    contract.salary = new_salary
                    contract.release_clause = new_salary * 50
                    contract.save()
                else:
                    # Free Agent
                    Contract.objects.create(
                        player=player, team=buyer_team, salary=new_salary, release_clause=new_salary * 50
                    )

            messages.success(request, f"Negócio fechado! {player.name} contratado via multa.")
            return redirect('my_team')

        # OFERTA DE NEGOCIAÇÃO
        else:
            if not hasattr(player, 'contract'):
                 messages.error(request, "Para Free Agents, pague o valor total (multa zero).")
                 return redirect('make_offer', player_id=player.id)

            seller_team = player.contract.team
            
            existing = TransferOffer.objects.filter(player=player, buyer_team=buyer_team, status='PENDING').first()
            if existing:
                existing.value = offer_value
                existing.proposed_salary = new_salary
                existing.save()
            else:
                TransferOffer.objects.create(
                    player=player, buyer_team=buyer_team, seller_team=seller_team,
                    value=offer_value, proposed_salary=new_salary, status='PENDING'
                )
            
            Message.objects.create(
                team=seller_team,
                title="📩 Nova Oferta Recebida",
                content=f"O time {buyer_team.name} ofereceu $ {offer_value:,.0f} por {player.name}.",
                msg_type='TRANSFER'
            )

            messages.info(request, "Proposta enviada!")
            return redirect('transfer_market')

    return render(request, 'core/make_offer.html', {
        'player': player,
        'buyer_team': buyer_team,
        'min_salary': min_salary_req
    })

# ==================================================================================
# INBOX E PROPOSTAS
# ==================================================================================
@login_required
def inbox_view(request):
    user_team = Team.objects.filter(user=request.user).first()
    if not user_team: return redirect('my_team')
    
    messages_list = Message.objects.filter(team=user_team).order_by('-created_at')
    messages_list.filter(is_read=False).update(is_read=True)
    
    return render(request, 'core/inbox.html', {'team': user_team, 'messages_list': messages_list})

@login_required
def delete_message_view(request, msg_id):
    msg = get_object_or_404(Message, id=msg_id)
    if msg.team.user == request.user:
        msg.delete()
        messages.success(request, "Mensagem removida.")
    return redirect('inbox')

@login_required
def my_proposals_view(request):
    user_team = Team.objects.filter(user=request.user).first()
    if not user_team: return redirect('my_team')

    received_offers = TransferOffer.objects.filter(seller_team=user_team, status='PENDING').select_related('player', 'buyer_team')
    sent_offers = TransferOffer.objects.filter(buyer_team=user_team).order_by('-id').select_related('player', 'seller_team')

    return render(request, 'core/my_proposals.html', {'received_offers': received_offers, 'sent_offers': sent_offers})

@login_required
def respond_offer_view(request, offer_id, action):
    offer = get_object_or_404(TransferOffer, id=offer_id)
    user_team = Team.objects.filter(user=request.user).first()
    
    if offer.seller_team != user_team:
        messages.error(request, "Ação não permitida.")
        return redirect('my_proposals')

    if action == 'reject':
        offer.status = 'REJECTED'
        offer.save()
        Message.objects.create(
            team=offer.buyer_team, title="❌ Proposta Recusada",
            content=f"{user_team.name} recusou sua oferta por {offer.player.name}.", msg_type='TRANSFER'
        )
        messages.success(request, "Proposta recusada.")

    elif action == 'accept':
        buyer = offer.buyer_team
        seller = user_team
        
        with transaction.atomic():
            buyer.refresh_from_db() 
            if buyer.transfer_available < offer.value:
                messages.error(request, f"O time {buyer.name} não tem mais saldo.")
                return redirect('my_proposals')
            
            if buyer.wage_available < offer.proposed_salary:
                messages.error(request, f"O time {buyer.name} estourou o teto salarial.")
                return redirect('my_proposals')

            buyer.transfer_budget -= offer.value
            seller.transfer_budget += offer.value
            buyer.save()
            seller.save()
            
            contract = offer.player.contract
            contract.team = buyer
            contract.salary = offer.proposed_salary
            contract.release_clause = offer.proposed_salary * 50 
            contract.save()
            
            offer.status = 'ACCEPTED'
            offer.save()
            
            Message.objects.create(
                team=buyer, title="✅ OFERTA ACEITA!",
                content=f"Negócio fechado! {offer.player.name} é do seu time.", msg_type='TRANSFER'
            )
            messages.success(request, f"Venda realizada!")

    return redirect('my_proposals')

@login_required
def delete_offer_view(request, offer_id):
    offer = get_object_or_404(TransferOffer, id=offer_id)
    user_team = Team.objects.filter(user=request.user).first()
    
    if offer.buyer_team != user_team: return redirect('my_proposals')

    if offer.status == 'PENDING' and offer.seller_team:
        Message.objects.create(
            team=offer.seller_team, title="🚫 Oferta Retirada",
            content=f"{user_team.name} retirou a oferta por {offer.player.name}.", msg_type='TRANSFER'
        )
    
    offer.delete()
    messages.success(request, "Oferta removida.")
    return redirect('my_proposals')


@staff_member_required # Só admin pode acessar
def process_auction_results(request):
    current_season = Season.objects.filter(is_active=True).first()
    
    if not current_season:
        messages.error(request, "Não há temporada ativa.")
        return redirect('home')

    # Verifica se o prazo já acabou (com tolerância de fuso)
    now = timezone.localtime(timezone.now())
    if current_season.auction_end and now < current_season.auction_end:
        messages.warning(request, f"⚠️ O Leilão ainda está rolando! Ele só termina em {current_season.auction_end}.")
        return redirect('home')

    # Busca todos os leilões que ainda estão ABERTOS
    open_auctions = Auction.objects.filter(status='OPEN', season=current_season)
    
    processed_count = 0
    sold_count = 0
    
    for auction in open_auctions:
        # O método finish() que criamos no models.py já faz toda a mágica:
        # 1. Se tem winner -> Cria contrato, tira dinheiro.
        # 2. Se não tem -> Só fecha o leilão (jogador continua do sistema).
        result = auction.finish() 
        
        if "Vendido" in result:
            sold_count += 1
        processed_count += 1

    messages.success(request, f"✅ Apuração concluída! {processed_count} leilões finalizados. {sold_count} jogadores vendidos.")
    return redirect('market')

# Arquivo: core/views.py

# Arquivo: core/views.py

@login_required
def free_agents_view(request):
    team = get_object_or_404(Team, user=request.user)
    
    # MUDANÇA AQUI: Filtra apenas quem foi dispensado (is_free_agent=True)
    # E garante que não tenha contrato (por segurança)
    free_players = Player.objects.filter(contract__isnull=True, is_free_agent=True).order_by('-overall')

    if request.method == 'POST':
        player_id = request.POST.get('player_id')
        offered_salary = float(request.POST.get('salary_offer'))
        
        target_player = get_object_or_404(Player, id=player_id)

        # Validações...
        if Contract.objects.filter(player=target_player).exists():
            messages.error(request, "Já contratado.")
            return redirect('free_agents')

        min_salary = target_player.overall * 1000
        if offered_salary < min_salary:
            messages.error(request, f"Salário abaixo do mínimo ($ {min_salary}).")
            return redirect('free_agents')

        if team.wage_available < offered_salary:
            messages.error(request, "Sem teto salarial.")
            return redirect('free_agents')

        # Contratação
        Contract.objects.create(
            team=team,
            player=target_player,
            salary=offered_salary,
            acquired_price=0
        )
        
        # MUDANÇA AQUI: Remove a marcação de Free Agent (agora ele tem dono)
        target_player.is_free_agent = False
        target_player.save()
        
        messages.success(request, f"Contratação fechada! {target_player.name} é do {team.name}!")
        return redirect('my_team')

    return render(request, 'core/free_agents.html', {
        'players': free_players,
        'team': team
    })

# Arquivo: core/views.py
from .models import Championship, Match, Standing

@login_required
def league_dashboard(request, championship_id):
    championship = get_object_or_404(Championship, id=championship_id)
    user_team = Team.objects.filter(user=request.user).first()
    
    # Tabela
    standings = Standing.objects.filter(championship=championship)
    
    # Jogos do Usuário (Pendentes ou Conflito)
    my_matches = []
    if user_team:
        my_matches = Match.objects.filter(
            Q(home_team=user_team) | Q(away_team=user_team),
            championship=championship
        ).exclude(status='FINISHED').order_by('round_number')

    # Jogos Recentes (Resultados)
    recent_results = Match.objects.filter(
        championship=championship, status='FINISHED'
    ).order_by('-id')[:5]

    return render(request, 'core/league_dashboard.html', {
        'championship': championship,
        'standings': standings,
        'my_matches': my_matches,
        'recent_results': recent_results,
        'user_team': user_team
    })

@login_required
def submit_match_result(request, match_id):
    match = get_object_or_404(Match, id=match_id)
    user_team = get_object_or_404(Team, user=request.user)

    # Segurança: O usuário participa desse jogo?
    if user_team != match.home_team and user_team != match.away_team:
        messages.error(request, "Você não participa dessa partida.")
        return redirect('home')

    if request.method == 'POST':
        try:
            # O input no HTML será "meus gols" e "gols dele" para facilitar
            my_goals = int(request.POST.get('my_goals'))
            opponent_goals = int(request.POST.get('opponent_goals'))
            
            # Salva na coluna certa dependendo se é Mandante ou Visitante
            if user_team == match.home_team:
                match.home_mgr_submission_h = my_goals
                match.home_mgr_submission_a = opponent_goals
            else:
                match.away_mgr_submission_a = my_goals # Meus gols (Visitante)
                match.away_mgr_submission_h = opponent_goals # Gols dele (Mandante)
            
            match.save()
            
            # Roda a verificação de consenso
            is_finished = match.check_consensus()
            
            if is_finished:
                messages.success(request, "Resultado confirmado e validado! Tabela atualizada.")
            elif match.status == 'CONFLICT':
                messages.error(request, "⚠️ DIVERGÊNCIA! O resultado que você enviou não bate com o do oponente. Entrem em contato para corrigir.")
            else:
                messages.info(request, "Resultado enviado. Aguardando a confirmação do oponente.")
                
        except ValueError:
            messages.error(request, "Valores inválidos.")

    return redirect('league_dashboard', championship_id=match.championship.id)

# Arquivo: core/views.py

def current_league_view(request):
    """
    Função auxiliar que descobre qual o campeonato ativo
    e redireciona o usuário para o dashboard dele.
    """
    # Pega o primeiro campeonato marcado como ativo
    active_champ = Championship.objects.filter(is_active=True).first()
    
    if active_champ:
        # Se achou, manda para a tela oficial
        return redirect('league_dashboard', championship_id=active_champ.id)
    else:
        # Se não tem campeonato rolando, avisa e volta pra home
        messages.warning(request, "Nenhum campeonato está ativo no momento.")
        return redirect('my_team')