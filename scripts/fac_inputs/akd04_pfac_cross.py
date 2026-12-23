from pfac import fac

fac.MemENTable("ar2_pfac.lev.b")
fac.CECross("ar2_pfac.ce.b", "test_cross.txt", 0, 2, [16.0, 18.0, 20.0, 30.0, 50.0, 100.0])
print("CROSS_OK")
