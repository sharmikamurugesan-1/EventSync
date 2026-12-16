from django.urls import re_path
from apps.checkin.consumers import CheckInLiveConsumer

websocket_urlpatterns = [
    re_path(r"ws/checkin/(?P<event_id>\d+)/$", CheckInLiveConsumer.as_asgi()),
]
