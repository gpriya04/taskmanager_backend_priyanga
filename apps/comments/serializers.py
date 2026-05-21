from rest_framework import serializers
from apps.users.serializers import UserSerializer
from .models import TaskComment


class TaskCommentSerializer(serializers.ModelSerializer):
    user_details = UserSerializer(source='user', read_only=True)
    
    class Meta:
        model = TaskComment
        fields = ['id', 'task', 'user', 'user_details', 'comment', 'created_at']
        read_only_fields = ['id', 'user', 'created_at']
