import os
from infrastructure.banco import iniciar
from api.servidor import servidor

if __name__ == '__main__':
    iniciar()
    print('API em http://127.0.0.1:' + os.environ.get('PORT','8000') + '/docs')
    servidor(os.environ.get('HOST','127.0.0.1'),int(os.environ.get('PORT','8000'))).serve_forever()
