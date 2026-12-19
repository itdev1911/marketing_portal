"""Форма обратной связи (CreateView, доступна без входа)."""
from django.contrib import messages
from django.core.cache import cache
from django.shortcuts import redirect
from django.urls import reverse_lazy
from django.views.generic import CreateView

from apps.audit.services import get_client_ip

from .forms import FeedbackForm
from .models import Feedback

LIMIT_PER_HOUR = 5  # не более 5 обращений в час с одного IP


class FeedbackCreateView(CreateView):
    model = Feedback
    form_class = FeedbackForm
    template_name = "feedback/form.html"
    success_url = reverse_lazy("feedback:create")

    def _ip(self):
        # За Nginx REMOTE_ADDR — адрес прокси, поэтому берём реальный IP из X-Forwarded-For
        return get_client_ip(self.request) or "unknown"

    def get_initial(self):
        user = self.request.user
        if user.is_authenticated:
            return {"name": user.get_full_name(), "email": user.email}
        return {}

    def form_valid(self, form):
        key = f"feedback_rate:{self._ip()}"
        if form.is_spam:
            # Бот: делаем вид, что всё принято, но ничего не сохраняем
            messages.success(self.request, "Спасибо! Ваше обращение отправлено.")
            return redirect(self.success_url)
        if cache.get(key, 0) >= LIMIT_PER_HOUR:
            form.add_error(None, "Слишком много обращений. Повторите попытку позже.")
            return self.form_invalid(form)
        response = super().form_valid(form)
        cache.set(key, cache.get(key, 0) + 1, 3600)
        messages.success(self.request, "Спасибо! Ваше обращение отправлено.")
        return response
