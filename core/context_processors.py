# Arquivo: core/context_processors.py
from .models import Season, Message, Team

def current_season(request):
    """Injeta a temporada ativa em todas as páginas"""
    season = Season.objects.filter(is_active=True).first()
    return {'season': season}

def unread_messages(request):
    """Injeta a contagem de mensagens não lidas no menu"""
    count = 0
    if request.user.is_authenticated:
        # Verifica se o usuário tem um time antes de buscar mensagens
        # (Admins as vezes não têm time, o que causaria erro)
        if Team.objects.filter(user=request.user).exists():
            count = Message.objects.filter(team__user=request.user, is_read=False).count()
    
    return {'unread_count': count}