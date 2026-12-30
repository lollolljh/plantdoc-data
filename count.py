"""농진청이 개방한 병, 해충 사진 수를 묻는다"""
import sys
sys.argv = [sys.argv[0], '/tmp/x', '0', '1']
from fetch import api
print(*(api(p, pageNo=1, numOfRows=1)['totalCount'] for p in ('pestapi_2_1/disease_images', 'pestapi_2_2/pest_images')))
