
# Standard Library
from builtins import str
import locale
import os

# Third Party Stuff
import googleapiclient.discovery
import httplib2
import oauth2client.client
import oauth2client.file
from googleapiclient.http import MediaFileUpload
from django.conf import settings

# Spoken Tutorial Stuff
from youtube.models import *

youtube_scope_urls = ["https://www.googleapis.com/auth/youtube.upload", "https://www.googleapis.com/auth/youtube"]
client_secrets_file = os.path.join(settings.BASE_DIR, 'youtube', 'client_secret.json')
credentials_file = os.path.join(settings.BASE_DIR, 'youtube', '.youtube-upload-credentials.json')


def to_utf8(s):
    # Return a Unicode string, decoding bytes if necessary (Python 3 compatible)
    if isinstance(s, bytes):
        current = locale.getpreferredencoding()
        return s.decode(current if current else "utf-8")
    return s


def get_flow(redirect_uri=None):
    flow = oauth2client.client.flow_from_clientsecrets(client_secrets_file, scope=youtube_scope_urls)
    flow.redirect_uri = redirect_uri or settings.YOUTUBE_REDIRECT_URL
    return flow


def get_storage():
    return oauth2client.file.Storage(credentials_file)


def get_youtube_credential():
    storage = get_storage()
    credential = storage.get()

    if credential and not credential.invalid:
        try:
            http = credential.authorize(httplib2.Http())
            return googleapiclient.discovery.build("youtube", "v3", http=http)
        except Exception:
            return None

    return None


def get_auth_url(redirect_uri=None, state=None):
    """Google sends "state" back to /youtube/oauth2callback/, which only accepts the value of its own session."""
    flow = get_flow(redirect_uri)
    return flow.step1_get_authorize_url(state=state)


def store_youtube_credential(code, redirect_uri=None):
    flow = get_flow(redirect_uri)
    storage = get_storage()
    credential = flow.step2_exchange(code, http=None)
    storage.put(credential)


def resumable_upload(insert_request):
    response = None
    while response is None:
        try:
            status, response = insert_request.next_chunk()
            if response is not None:
                return response
        except Exception as e:
            return {'error': str(e)}

    return {'error': 'something went wrong'}


def upload_video(service, options):
    try:
        body = dict(
            snippet=dict(
                title=to_utf8(options.get('title')),
                description=to_utf8(options.get('description') or ""),
                tags=options.get('tags'),
                categoryId=27
            ),
            status=dict(
                privacyStatus=options.get('privacyStatus', 'public')
            )
        )
        insert_request = service.videos().insert(
            part=",".join(list(body.keys())),
            body=body,
            media_body=MediaFileUpload(
                options.get('file'),
                chunksize=-1,
                resumable=True
            )
        )
        response = resumable_upload(insert_request)
        return response

    except Exception as e:
        return {'error': str(e)}


def create_playlist(service, title, description):
    try:
        body = dict(
            snippet=dict(
                title=to_utf8(title),
                description=to_utf8(description)
            ),
            status=dict(
                privacyStatus="private"
            )
        )
        playlist = service.playlists().insert(
            part=",".join(list(body.keys())),
            body=body
        ).execute()

        if playlist and 'id' in playlist:
            return playlist['id']
    except Exception:
        pass

    return None


def add_to_playlist(service, video_id, playlist_id, position=0):
    try:
        body = dict(
            snippet=dict(
                playlistId=playlist_id,
                resourceId=dict(
                    kind="youtube#video",
                    videoId=video_id
                )
            )
        )

        if position:
            body["snippet"]["position"] = position

        playlist_item = service.playlistItems().insert(
            part=",".join(list(body.keys())),
            body=body
        ).execute()

        if playlist_item and 'id' in playlist_item:
            return playlist_item['id']
    except Exception as e:
        print(e)

    return None


def update_playlistitem_position(service, item_id, video_id, playlist_id, position):
    try:
        body = dict(
            id=item_id,
            snippet=dict(
                playlistId=playlist_id,
                resourceId=dict(
                    kind="youtube#video",
                    videoId=video_id),
                position=position
            )
        )

        playlist_item = service.playlistItems().update(
            part=",".join(list(body.keys())),
            body=body
        ).execute()

        if playlist_item and 'id' in playlist_item:
            return playlist_item['id']
    except Exception as e:
        print(e)

    return None


def delete_video(service, video_id):
    try:
        service.videos().delete(id=video_id).execute()
        return True
    except Exception as e:
        print(e)
    return None


def delete_playlist(service, playlist_id):
    try:
        service.playlists().delete(id=playlist_id).execute()
        return True
    except Exception as e:
        print(e)
    return None


def delete_playlistitem(service, playlist_item_id):
    try:
        service.playlistItems().delete(id=playlist_item_id).execute()
        return True
    except Exception as e:
        print(e)
    return None


def fetch_playlists(service):
    """Fetch all playlists from authenticated user's channel."""
    try:
        playlists = []
        request = service.playlists().list(
            part='snippet',
            mine=True,
            maxResults=50
        )
        
        while request:
            response = request.execute()
            
            if 'items' in response:
                for item in response['items']:
                    playlists.append({
                        'id': item['id'],
                        'title': item['snippet']['title']
                    })
            
            if 'nextPageToken' in response:
                request = service.playlists().list(
                    part='snippet',
                    mine=True,
                    maxResults=50,
                    pageToken=response['nextPageToken']
                )
            else:
                break
        
        return playlists
    except Exception as e:
        print(f"Error fetching playlists: {e}")
        return []


def set_video_thumbnail(service, video_id, thumbnail_path):
    # Set custom thumbnail for the video
    try:
        if not os.path.isfile(thumbnail_path):
            raise FileNotFoundError(f"Thumbnail not found: {thumbnail_path}")
        
        media = MediaFileUpload(thumbnail_path, mimetype='image/jpeg')
        
        service.thumbnails().set(
            videoId=video_id,
            media_body=media
        ).execute()
        
        return True
    except Exception as e:
        print(f"Error setting thumbnail: {e}")
        return False


def add_video_to_playlist(service, video_id, playlist_id, position=None):
    # Add video to playlist at specified position 
    if position is not None:
        return add_to_playlist(service, video_id, playlist_id, int(position))
    return add_to_playlist(service, video_id, playlist_id)
