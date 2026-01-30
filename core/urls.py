# Arquivo: core/urls.py
from django.urls import path
from django.contrib.auth import views as auth_views
from . import views

urlpatterns = [
    path('', views.market_view, name='market'),
    path('my-team/', views.my_team_view, name='my_team'),
    path('player/<int:player_id>/', views.player_detail_view, name='player_detail'),
    path('contract/<int:player_id>/', views.manage_contract, name='manage_contract'),
    path('adjust-budget/', views.adjust_budget_view, name='adjust_budget'),
    path('transfer-market/', views.transfer_market_view, name='transfer_market'),
    path('make-offer/<int:player_id>/', views.make_offer_view, name='make_offer'),
    path('inbox/', views.inbox_view, name='inbox'),
    path('inbox/delete/<int:msg_id>/', views.delete_message_view, name='delete_message'),
    path('my-proposals/', views.my_proposals_view, name='my_proposals'),
    path('respond-offer/<int:offer_id>/<str:action>/', views.respond_offer_view, name='respond_offer'),
    path('delete-offer/<int:offer_id>/', views.delete_offer_view, name='delete_offer'),
    path('sistema/apurar-leilao/', views.process_auction_results, name='process_auction'),
    path('free-agents/', views.free_agents_view, name='free_agents'),
    path('login/', auth_views.LoginView.as_view(template_name='core/login.html'), name='login'),
    path('logout/', auth_views.LogoutView.as_view(), name='logout'),
    path('league/<int:championship_id>/', views.league_dashboard, name='league_dashboard'),
    path('match/<int:match_id>/submit/', views.submit_match_result, name='submit_match_result'),
    path('league/current/', views.current_league_view, name='league_home'),
    path('', views.my_team_view, name='home'),
    path('my-team/', views.my_team_view, name='my_team'),
]