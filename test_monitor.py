import unittest
from monitor import prepare_report, chunks, stock_number

def row(name,good,stock,mode="Selling",status="Open",region="Ardveil"):
    return {"name":name,"good":good,"stock":stock,"mode":mode,"status":status,"region":region,"deals":""}

class MonitorTests(unittest.TestCase):
    def setUp(self):
        self.config={"preferred_region":"Ardveil","low_stock_threshold":64,
          "shops":[{"name":"North_Heal","initial_good":"Sand"},{"name":"Bones","initial_good":"Bone"},
                   {"name":"rawporkchopIN","initial_good":None}]}

    def test_switched_good_and_missing(self):
        rows=[row("North_Heal","Sugar","32"),row("Bones","Bone","0",status="Sold out")]
        lines,state=prepare_report(self.config,{"rows":rows,"failures":[]},{})
        result="\n".join(lines)
        self.assertIn("Sand → **Sugar**",result)
        self.assertIn("**32** · low stock",result)
        self.assertIn("**0** · sold out",result)
        self.assertIn("rawporkchopIN` — not listed",result)
        self.assertEqual(state["north_heal"]["good"],"Sugar")
        self.assertNotIn("rawporkchopin",state)

    def test_buying_not_zero(self):
        rows=[row("Bones","Bone","—","Buying","Out of gold")]
        lines,state=prepare_report(self.config,{"rows":rows,"failures":["Sugar"]},{})
        self.assertIn("stock not published","\n".join(lines))
        self.assertIsNone(state["bones"]["stock"])
        self.assertIn("partial market scan","\n".join(lines))

    def test_duplicate_region_and_net_stock(self):
        rows=[row("Bones","Bone","128",region="Other"),row("bones","Bone","96")]
        lines,state=prepare_report(self.config,{"rows":rows,"failures":[]},
            {"bones":{"good":"Bone","stock":64,"mode":"Selling"}})
        self.assertEqual(state["bones"]["stock"],96)
        self.assertIn("(+32 net)","\n".join(lines))

    def test_state_preserved_for_unlisted(self):
        old={"bones":{"good":"Leather","stock":100}}
        _,state=prepare_report(self.config,{"rows":[row("North_Heal","Sand","1")],"failures":[]},old)
        self.assertEqual(state["bones"],old["bones"])

    def test_numbers_and_chunks(self):
        self.assertEqual(stock_number("1,024"),1024)
        self.assertIsNone(stock_number("—"))
        messages=chunks(["🟢 "+("a"*80)]*45)
        self.assertGreater(len(messages),1)
        self.assertTrue(all(len(m.encode("utf-16-le"))//2<=1900 for m in messages))

if __name__=="__main__":
    unittest.main()
