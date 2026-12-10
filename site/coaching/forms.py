import re

from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import UserCreationForm
from django.core.exceptions import ValidationError

from .models import CARRIERS, CAUSES, DIVISIONS, REF_PLAYED, TIERS, Game, RefComp

YES_NO = [("1", "Oui"), ("0", "Non")]
BOOLEANS = ("hit_50", "no_guide", "knew_contest", "pivot", "repositioned")

# Les questions du bilan arrivent avec la phase du joueur : un débutant n'en voit qu'une poignée.
QUESTIONS_BY_PHASE = {
    0: ["gold_left"],
    1: ["hit_50", "no_guide"],
    2: ["level_45", "idle_components"],
    3: ["knew_contest", "pivot"],
    4: ["repositioned", "patch"],
    5: ["turning_round"],
}
ALWAYS = ["played_on", "queue", "placement", "comp", "ref_played", "cause", "cause_note", "tier", "division", "lp"]


def yes_no(label, help_text=""):
    return forms.TypedChoiceField(label=label, help_text=help_text, choices=YES_NO, required=False, widget=forms.RadioSelect,
                                  coerce=lambda v: v == "1", empty_value=None)


class GameForm(forms.ModelForm):
    placement = forms.TypedChoiceField(label="Ta place", choices=[(i, str(i)) for i in range(1, 9)], coerce=int,
                                       widget=forms.RadioSelect)
    queue = forms.ChoiceField(label="File", choices=Game.QUEUES, widget=forms.RadioSelect, initial="classee")
    hit_50 = yes_no("As-tu atteint 50 or pendant le stage 3 ?", "Entre 3-1 et 3-7, au moins une fois.")
    no_guide = yes_no("As-tu joué sans ouvrir de guide ?", "Ni site de compos, ni vidéo, pendant la partie.")
    knew_contest = yes_no("Savais-tu qui te contestait avant le stage 4 ?", "Qui collectionnait ton porteur ou jouait tes traits.")
    pivot = yes_no("As-tu changé de compo en cours de partie ?")
    repositioned = yes_no("As-tu repositionné à chaque round du stage 5 ?", "Réponds non si tu es sorti avant le stage 5.")
    ref_played = forms.ChoiceField(label="Qu'as-tu joué ?", choices=REF_PLAYED, required=False, widget=forms.RadioSelect)

    class Meta:
        model = Game
        fields = ["played_on", "queue", "placement", "comp", "ref_played", "gold_left", "hit_50", "no_guide", "level_45", "idle_components",
                  "knew_contest", "pivot", "repositioned", "cause", "cause_note", "turning_round", "tier", "division", "lp", "patch"]
        labels = {
            "played_on": "Date", "comp": "Ta compo", "gold_left": "Or restant à ton élimination",
            "level_45": "Ton niveau à 4-5", "idle_components": "Composants en attente au stage 3, au pire",
            "cause": "Ce qui t'a coûté la partie", "cause_note": "En une phrase",
            "turning_round": "Round où la partie a basculé", "tier": "Ton rang après la partie", "division": "Division",
            "lp": "LP", "patch": "Patch",
        }
        help_texts = {
            "comp": "Le nom que tu lui donnes, toujours le même : « Pentakill », « reroll Annie ».",
            "gold_left": "Laisse vide si tu as fini 1er.",
            "level_45": "Laisse vide si tu es sorti avant.",
            "idle_components": "Le plus grand nombre de composants non combinés que tu as eu pendant le stage 3.",
            "cause_note": "Une décision, pas la malchance : « j'ai relancé à 3-1 et je n'ai jamais eu 50 or ».",
            "turning_round": "Au format 4-1.",
            "patch": "Par exemple 19.1.",
        }
        widgets = {
            "played_on": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
            "comp": forms.TextInput(attrs={"list": "comps", "autocomplete": "off"}),
            "gold_left": forms.NumberInput(attrs={"inputmode": "numeric", "min": 0, "max": 300}),
            "level_45": forms.NumberInput(attrs={"inputmode": "numeric", "min": 1, "max": 10}),
            "idle_components": forms.NumberInput(attrs={"inputmode": "numeric", "min": 0, "max": 12}),
            "lp": forms.NumberInput(attrs={"inputmode": "numeric", "min": 0, "max": 3000}),
            "turning_round": forms.TextInput(attrs={"inputmode": "numeric", "placeholder": "4-1", "size": 5}),
            "patch": forms.TextInput(attrs={"placeholder": "19.1", "size": 6}),
        }

    def __init__(self, *args, phase=0, ref_comp=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.ref_comp = ref_comp
        if ref_comp:                                # les boutons portent les noms que le joueur a donnés
            self.fields["ref_played"].choices = [("ref", "Ma compo : %s" % ref_comp.name),
                                                 ("repli", "Mon repli : %s" % ref_comp.fallback), ("autre", "Autre chose")]
        elif not self.instance.ref_played:          # sans compo de référence, la compo se tape comme avant
            del self.fields["ref_played"]
        self.fields["cause"].choices = [("", "Choisis la cause principale")] + list(CAUSES)
        self.fields["tier"].choices = [("", "Pas de rang à noter")] + list(TIERS)
        self.fields["division"].choices = [("", "–")] + list(DIVISIONS)
        shown = set(ALWAYS)
        for level, names in QUESTIONS_BY_PHASE.items():
            if level <= phase:
                shown.update(names)
        for name in list(self.fields):
            # Une réponse déjà donnée reste modifiable, même si la question n'est plus posée.
            if name not in shown and getattr(self.instance, name, None) in (None, ""):
                del self.fields[name]
        for name in BOOLEANS:                       # les boutons Oui / Non attendent « 1 » ou « 0 »
            value = getattr(self.instance, name, None)
            if name in self.fields and value is not None:
                self.initial[name] = "1" if value else "0"
        self.questions = [f for f in ("gold_left", "hit_50", "no_guide", "level_45", "idle_components", "knew_contest", "pivot",
                                      "repositioned", "turning_round", "patch") if f in self.fields]

    def clean_turning_round(self):
        value = (self.cleaned_data.get("turning_round") or "").strip()
        if value and not re.fullmatch(r"[1-9]-[1-7]", value):
            raise forms.ValidationError("Écris le round comme dans le jeu : 4-1.")
        return value

    def clean_comp(self):
        return " ".join((self.cleaned_data.get("comp") or "").split())

    def clean(self):
        data = super().clean()
        choice = data.get("ref_played")
        # Le nom de la compo est recopié dans `comp`, au moment de la réponse : une partie déjà notée garde le sien
        # quand le joueur change de compo de référence.
        if self.ref_comp and choice in ("ref", "repli") and (not self.instance.pk or "ref_played" in self.changed_data):
            data["comp"] = self.ref_comp.name if choice == "ref" else self.ref_comp.fallback
        if data.get("placement") == 1 and "gold_left" in self.fields:
            data["gold_left"] = None                # le vainqueur n'est pas éliminé
        if data.get("tier") in ("master", "grandmaster", "challenger"):
            data["division"] = None
        return data


class RefCompForm(forms.ModelForm):
    """Choisir sa compo de référence et son repli : des noms libres, aucune liste fournie par le site."""

    carrier = forms.ChoiceField(label="Son porteur", choices=CARRIERS, widget=forms.RadioSelect)

    class Meta:
        model = RefComp
        fields = ["name", "carrier", "fallback"]
        labels = {"name": "Ta compo de référence", "fallback": "Ton repli"}
        help_texts = {
            "name": "Le nom que tu lui donnes : « Pentakill », « reroll Annie ».",
            "carrier": "Physique s'il veut des épées et des arcs, magique s'il veut des bâtons et des larmes.",
            "fallback": "Une autre compo avec un porteur du même type, pour que tes objets servent encore.",
        }
        widgets = {"name": forms.TextInput(attrs={"autocomplete": "off"}),
                   "fallback": forms.TextInput(attrs={"autocomplete": "off"})}

    def clean_name(self):
        return " ".join(self.cleaned_data["name"].split())

    def clean_fallback(self):
        return " ".join(self.cleaned_data["fallback"].split())

    def clean(self):
        data = super().clean()
        if data.get("name") and data.get("fallback") and data["name"].lower() == data["fallback"].lower():
            self.add_error("fallback", "Le repli est une autre compo que ta compo de référence.")
        return data


# ------------------------------------------------------------------ comptes

class SignupForm(UserCreationForm):
    """Un nom et un mot de passe, rien d'autre : le site ne demande ni e-mail ni nom réel."""

    site = forms.CharField(required=False)              # piège à robots : le champ est caché, un humain le laisse vide

    class Meta(UserCreationForm.Meta):
        model = get_user_model()
        fields = ("username",)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["username"].widget.attrs.update(autocomplete="username", maxlength=30, autofocus=True)
        self.fields["password1"].widget.attrs.update(autocomplete="new-password")
        self.fields["password2"].widget.attrs.update(autocomplete="new-password")
        self.fields["site"].widget.attrs.update(tabindex="-1", autocomplete="off")

    def clean_username(self):
        name = super().clean_username()                 # None quand le nom est déjà pris : l'erreur est déjà posée
        if name and len(name) > 30:
            raise ValidationError("30 caractères au plus.")
        return name

    def clean_site(self):
        if self.cleaned_data.get("site"):
            raise ValidationError("Inscription refusée.")
        return ""


class DeleteAccountForm(forms.Form):
    """Supprimer son compte demande son mot de passe : un onglet resté ouvert ne suffit pas."""

    password = forms.CharField(label="Ton mot de passe", widget=forms.PasswordInput(attrs={"autocomplete": "current-password"}))

    def __init__(self, user, *args, **kwargs):
        self.user = user
        super().__init__(*args, **kwargs)

    def clean_password(self):
        password = self.cleaned_data["password"]
        if not self.user.check_password(password):
            raise ValidationError("Mot de passe incorrect.")
        return password
