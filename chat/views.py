from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from llm.client import run_support_chat

from .intents import classify_support_intent
from .models import ChatMessage, ChatSession


class ChatView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    """
    POST /api/chat/
    Body: { "message": "...", "session_id": "<uuid optional>" }
    """

    def post(self, request):
        message = (request.data.get("message") or "").strip()
        if not message:
            return Response(
                {"error": "message is required", "intent": classify_support_intent("", [])},
                status=status.HTTP_400_BAD_REQUEST,
            )

        session_id = request.data.get("session_id")
        if session_id:
            try:
                session = ChatSession.objects.get(pk=session_id)
            except (ChatSession.DoesNotExist, ValueError):
                return Response(
                    {
                        "error": "invalid or unknown session_id",
                        "intent": classify_support_intent(message, []),
                    },
                    status=status.HTTP_404_NOT_FOUND,
                )
        else:
            session = ChatSession.objects.create()

        ChatMessage.objects.create(
            session=session,
            role=ChatMessage.Role.USER,
            content=message,
        )

        history = list(
            session.messages.order_by("created_at").values("role", "content")
        )
        intent = classify_support_intent(message, history[:-1])
        result = run_support_chat(history)

        ChatMessage.objects.create(
            session=session,
            role=ChatMessage.Role.ASSISTANT,
            content=result["reply"],
        )

        return Response(
            {
                "session_id": str(session.id),
                "reply": result["reply"],
                "handoff": bool(result.get("handoff")),
                "intent": intent,
            }
        )
