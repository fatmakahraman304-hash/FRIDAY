import json
import unittest
from unittest.mock import MagicMock, patch
from plugins._map_route import route

class RouteTests(unittest.TestCase):
    def response(self, data):
        r=MagicMock();r.__enter__.return_value.read.return_value=json.dumps(data).encode();return r
    def test_route_geometry_and_metrics(self):
        data={'code':'Ok','routes':[{'geometry':{'coordinates':[[29,41],[30,40]]},'distance':150000,'duration':7200}]}
        p={'lat':41,'lon':29,'name':'A'}
        with patch('plugins._map_route.urlopen',return_value=self.response(data)):
            result=route(p,p)
        self.assertEqual(result['distance'],150000)
        self.assertEqual(len(result['points']),2)
    def test_the_pair_that_lies_together_is_meant(self):
        from plugins._map_route import pair
        near, far = {'lat':35.17,'lon':33.36,'name':'Lefkoşa'}, {'lat':-20.0,'lon':57.5,'name':'Mağusa sokağı'}
        town = {'lat':35.12,'lon':33.94,'name':'Gazimağusa'}
        self.assertEqual(pair([far, town],[near])[0], town)
    def test_the_second_server_stands_in(self):
        data={'code':'Ok','routes':[{'geometry':{'coordinates':[[29,41],[30,40]]},'distance':69023,'duration':4141}]}
        p={'lat':41,'lon':29,'name':'A, İl, Ülke'}
        with patch('plugins._map_route.urlopen',side_effect=[OSError('dolu'),self.response(data)]) as get:
            got=route(p,p)
        self.assertEqual((get.call_count,got['words'],got['start']),(2,'69 km, arabayla 1 saat 9 dakika','A'))
    def test_no_route_is_not_success(self):
        p={'lat':0,'lon':0,'name':'A'}
        with patch('plugins._map_route.urlopen',return_value=self.response({'code':'NoRoute'})):
            with self.assertRaises(ValueError): route(p,p)
