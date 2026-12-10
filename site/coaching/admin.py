from django.contrib import admin

from .models import Declaration, DrillRun, Game, LessonProgress, RefComp


@admin.register(Game)
class GameAdmin(admin.ModelAdmin):
    list_display = ("played_on", "owner", "queue", "placement", "comp", "ref_played", "tier", "lp")
    list_filter = ("queue", "tier", "owner")


@admin.register(LessonProgress)
class LessonProgressAdmin(admin.ModelAdmin):
    list_display = ("lesson", "owner", "best", "tries", "done_at")


@admin.register(DrillRun)
class DrillRunAdmin(admin.ModelAdmin):
    list_display = ("created_at", "owner", "drill", "correct", "total")
    list_filter = ("drill", "owner")


@admin.register(RefComp)
class RefCompAdmin(admin.ModelAdmin):
    list_display = ("chosen_at", "owner", "name", "carrier", "fallback", "checked_at")


admin.site.register(Declaration)
