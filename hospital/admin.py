from django.contrib import admin

from hospital.models import UserAttribute


@admin.register(UserAttribute)
class UserAttributeAdmin(admin.ModelAdmin):
    list_display = (
        "user",
        "role",
        "experience_years",
        "contract_work_ratio",
        "max_consecutive_workdays",
        "can_supervise_new_staff",
        "requires_supervision",
    )
    list_filter = (
        "role",
        "can_supervise_new_staff",
        "requires_supervision",
    )
    search_fields = ("user__username", "user__first_name", "user__last_name")
    fieldsets = (
        (None, {"fields": ("user", "role", "address", "date_of_birth", "remark")}),
        (
            "勤務表の条件",
            {
                "fields": (
                    "experience_years",
                    "can_supervise_new_staff",
                    "requires_supervision",
                    "contract_work_ratio",
                    "max_consecutive_workdays",
                )
            },
        ),
    )
