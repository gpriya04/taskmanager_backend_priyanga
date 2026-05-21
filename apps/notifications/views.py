from rest_framework import status, views
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from .models import Notification
from .serializers import NotificationSerializer


class NotificationListView(views.APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        user = request.user
        notifications = Notification.objects.filter(user=user).order_by('-created_at')
        
        # Count unread notifications
        unread_count = notifications.filter(is_read=False).count()
        
        # Pagination
        from rest_framework.pagination import PageNumberPagination
        paginator = PageNumberPagination()
        page = paginator.paginate_queryset(notifications, request, view=self)
        
        if page is not None:
            serializer = NotificationSerializer(page, many=True)
            response_data = paginator.get_paginated_response(serializer.data).data
            response_data['unread_count'] = unread_count
            return Response(response_data)
            
        serializer = NotificationSerializer(notifications, many=True)
        return Response({
            'results': serializer.data,
            'unread_count': unread_count
        })


class NotificationReadView(views.APIView):
    permission_classes = [IsAuthenticated]

    def patch(self, request):
        user = request.user
        notification_ids = request.data.get('notification_ids') # Optional list of specific ids
        
        if notification_ids:
            if not isinstance(notification_ids, list):
                return Response({'detail': 'notification_ids must be a list.'}, status=status.HTTP_400_BAD_REQUEST)
            notifications = Notification.objects.filter(user=user, id__in=notification_ids)
        else:
            # Mark all as read
            notifications = Notification.objects.filter(user=user, is_read=False)
            
        updated_count = notifications.update(is_read=True)
        return Response({
            'message': f"Marked {updated_count} notification(s) as read.",
            'unread_count': Notification.objects.filter(user=user, is_read=False).count()
        }, status=status.HTTP_200_OK)
