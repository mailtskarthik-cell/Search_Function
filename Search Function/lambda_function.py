import base64
import json
import os
import urllib.parse

import boto3
import urllib3
from botocore.auth import SigV4Auth
from botocore.awsrequest import AWSRequest

REGION = os.environ.get('AWS_REGION', 'us-east-2')
HOST = os.environ['OPENSEARCH_ENDPOINT'].rstrip('/')
INDEX = os.environ.get('OPENSEARCH_INDEX', 'mygoogle')

http = urllib3.PoolManager()
session = boto3.Session()


def opensearch_request(method, path, body=None):
    """Send a SigV4-signed request to the OpenSearch domain."""
    url = HOST + path
    data = json.dumps(body) if body is not None else None
    request = AWSRequest(method=method, url=url, data=data,
                         headers={'Content-Type': 'application/json'})
    SigV4Auth(session.get_credentials(), 'es', REGION).add_auth(request)
    response = http.request(method, url, body=data, headers=dict(request.headers))
    return response.status, response.data.decode('utf-8')


def respond(status, payload):
    return {
        'statusCode': status,
        'isBase64Encoded': False,
        'headers': {
            'Content-Type': 'application/json',
            'Access-Control-Allow-Origin': '*',
        },
        'body': json.dumps(payload),
    }


def lambda_handler(event, context):
    try:
        body = event.get('body') or ''
        if event.get('isBase64Encoded'):
            body = base64.b64decode(body).decode('utf-8')
        form = urllib.parse.parse_qs(body)
        term = (form.get('searchTerm') or [''])[0].strip()
        print('Search term:', term)
        if not term:
            return respond(400, {'message': 'searchTerm is required'})

        query = {
            'size': 25,
            'query': {
                'multi_match': {
                    'query': term,
                    'fields': ['Title', 'Author', 'Date', 'Body'],
                }
            },
            'fields': ['Title', 'Author', 'Date', 'Summary'],
        }
        status, text = opensearch_request('POST', '/' + INDEX + '/_search', query)
        if status != 200:
            print('OpenSearch returned', status, text)
            return respond(502, {'message': 'Search failed', 'status': status})

        hits = json.loads(text)['hits']['hits']
        print('Hits:', len(hits))
        if not hits:
            return respond(404, [])
        return respond(200, hits)

    except Exception as e:
        print('Exception is', str(e))
        return respond(500, {'status': False, 'message': str(e)})
