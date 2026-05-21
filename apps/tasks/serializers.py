from rest_framework import serializers
from apps.users.models import User
from apps.users.serializers import UserSerializer
from .models import Task, TaskMember


class TaskMemberSerializer(serializers.ModelSerializer):
    user_details = UserSerializer(source='user', read_only=True)
    
    class Meta:
        model = TaskMember
        fields = [
            'id', 'task', 'user', 'invited_email', 
            'invitation_status', 'joined_at', 'created_at', 'user_details'
        ]
        read_only_fields = ['id', 'joined_at', 'created_at']


class TaskSerializer(serializers.ModelSerializer):
    created_by_details = UserSerializer(source='created_by', read_only=True)
    members = TaskMemberSerializer(source='memberships', many=True, read_only=True)
    
    class Meta:
        model = Task
        fields = [
            'id', 'uuid', 'created_by', 'created_by_details', 'title', 
            'description', 'status', 'priority', 'due_date', 
            'created_at', 'updated_at', 'members'
        ]
        read_only_fields = ['id', 'uuid', 'created_by', 'created_at', 'updated_at']


class TaskCreateUpdateSerializer(serializers.ModelSerializer):
    class Meta:
        model = Task
        fields = ['title', 'description', 'status', 'priority', 'due_date']
