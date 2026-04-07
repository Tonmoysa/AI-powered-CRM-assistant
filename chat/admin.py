from django.contrib import admin

from .models import ChatMessage, ChatSession


class ChatMessageInline(admin.TabularInline):
    model = ChatMessage
    extra = 0
    readonly_fields = ("role", "content", "created_at")


@admin.register(ChatSession)
class ChatSessionAdmin(admin.ModelAdmin):
    list_display = ("id", "created_at", "message_count")
    inlines = [ChatMessageInline]

    @admin.display(description="Messages")
    def message_count(self, obj: ChatSession) -> int:
        return obj.messages.count()


@admin.register(ChatMessage)
class ChatMessageAdmin(admin.ModelAdmin):
    list_display = ("session", "role", "short_content", "created_at")
    list_filter = ("role",)

    @admin.display(description="Content")
    def short_content(self, obj: ChatMessage) -> str:
        return obj.content[:60] + ("…" if len(obj.content) > 60 else "")
