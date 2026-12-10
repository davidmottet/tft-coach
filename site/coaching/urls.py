from django.contrib.auth.views import LogoutView
from django.urls import path

from . import views as v

urlpatterns = [
    path("", v.home, name="home"),
    path("sante/", v.health, name="health"),
    path("connexion/", v.CoachLoginView.as_view(), name="login"),
    path("deconnexion/", LogoutView.as_view(), name="logout"),
    path("inscription/", v.signup, name="signup"),
    path("compte/", v.account, name="account"),
    path("parcours/", v.course, name="course"),
    path("parcours/<slug:slug>/", v.lesson_detail, name="lesson"),
    path("parcours/<slug:slug>/fini/", v.lesson_done, name="lesson_done"),
    path("antiseche/", v.cheatsheet, name="cheatsheet"),
    path("entrainement/", v.drill_list, name="drills"),
    path("entrainement/<slug:name>/", v.drill_detail, name="drill"),
    path("entrainement/<slug:name>/fini/", v.drill_done, name="drill_done"),
    path("parties/", v.game_list, name="games"),
    path("parties/noter/", v.game_form, name="game_new"),
    path("parties/<int:pk>/", v.game_form, name="game_edit"),
    path("parties/<int:pk>/supprimer/", v.game_delete, name="game_delete"),
    path("ma-compo/", v.my_comp, name="my_comp"),
    path("progression/", v.progress, name="progress"),
    path("progression/declarer/<slug:key>/", v.declare, name="declare"),
]
