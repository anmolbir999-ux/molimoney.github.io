/* Markets the PC trainer covers. index = Yahoo symbol of the main index; stocks = large, liquid companies.
 * Symbols that Yahoo stops serving are skipped automatically (see the log). Add or remove freely. */
module.exports = [
  { id: 'india', name: 'India (NSE)', index: '^NSEI', ccy: 'INR', stocks: ['RELIANCE.NS', 'TCS.NS', 'HDFCBANK.NS', 'ICICIBANK.NS', 'INFY.NS', 'ITC.NS', 'LT.NS', 'SBIN.NS', 'BHARTIARTL.NS', 'KOTAKBANK.NS', 'AXISBANK.NS', 'HINDUNILVR.NS'] },
  { id: 'usa', name: 'USA (NYSE/Nasdaq)', index: '^GSPC', ccy: 'USD', stocks: ['AAPL', 'MSFT', 'NVDA', 'AMZN', 'GOOGL', 'META', 'JPM', 'XOM', 'JNJ', 'WMT', 'PG', 'KO'] },
  { id: 'uk', name: 'UK (LSE)', index: '^FTSE', ccy: 'GBP', stocks: ['SHEL.L', 'AZN.L', 'HSBA.L', 'ULVR.L', 'BP.L', 'GSK.L', 'RIO.L', 'BATS.L', 'LSEG.L', 'DGE.L'] },
  { id: 'germany', name: 'Germany (Xetra)', index: '^GDAXI', ccy: 'EUR', stocks: ['SAP.DE', 'SIE.DE', 'ALV.DE', 'DTE.DE', 'MBG.DE', 'BMW.DE', 'BAS.DE', 'MUV2.DE', 'IFX.DE', 'ADS.DE'] },
  { id: 'france', name: 'France (Euronext Paris)', index: '^FCHI', ccy: 'EUR', stocks: ['MC.PA', 'OR.PA', 'TTE.PA', 'SAN.PA', 'AIR.PA', 'BNP.PA', 'SU.PA', 'AI.PA', 'RMS.PA', 'EL.PA'] },
  { id: 'switzerland', name: 'Switzerland (SIX)', index: '^SSMI', ccy: 'CHF', stocks: ['NESN.SW', 'NOVN.SW', 'HOLN.SW', 'UBSG.SW', 'ZURN.SW', 'ABBN.SW', 'CFR.SW', 'SIKA.SW', 'LONN.SW', 'GIVN.SW'] },
  { id: 'japan', name: 'Japan (Tokyo)', index: '^N225', ccy: 'JPY', stocks: ['7203.T', '6758.T', '9984.T', '8306.T', '6861.T', '9432.T', '8035.T', '4063.T', '6098.T', '7974.T'] },
  { id: 'hongkong', name: 'Hong Kong (HKEX)', index: '^HSI', ccy: 'HKD', stocks: ['0700.HK', '9988.HK', '0005.HK', '1299.HK', '0941.HK', '3690.HK', '0388.HK', '2318.HK', '0883.HK', '1810.HK'] },
  { id: 'china', name: 'China (Shanghai)', index: '000001.SS', ccy: 'CNY', stocks: ['600519.SS', '601398.SS', '600036.SS', '601318.SS', '600900.SS', '601988.SS', '600276.SS', '601166.SS', '600030.SS', '601857.SS'] },
  { id: 'korea', name: 'South Korea (KRX)', index: '^KS11', ccy: 'KRW', stocks: ['005930.KS', '000660.KS', '035420.KS', '005380.KS', '051910.KS', '006400.KS', '035720.KS', '068270.KS', '105560.KS', '055550.KS'] },
  { id: 'australia', name: 'Australia (ASX)', index: '^AXJO', ccy: 'AUD', stocks: ['BHP.AX', 'CBA.AX', 'CSL.AX', 'NAB.AX', 'WBC.AX', 'ANZ.AX', 'WES.AX', 'MQG.AX', 'WOW.AX', 'TLS.AX'] },
  { id: 'singapore', name: 'Singapore (SGX)', index: '^STI', ccy: 'SGD', stocks: ['D05.SI', 'O39.SI', 'U11.SI', 'Z74.SI', 'C38U.SI', 'A17U.SI', 'F34.SI', 'C6L.SI', 'G13.SI', 'Y92.SI'] },
  { id: 'canada', name: 'Canada (TSX)', index: '^GSPTSE', ccy: 'CAD', stocks: ['RY.TO', 'TD.TO', 'SHOP.TO', 'ENB.TO', 'CNR.TO', 'BMO.TO', 'BNS.TO', 'CP.TO', 'TRI.TO', 'SU.TO'] },
  { id: 'brazil', name: 'Brazil (B3)', index: '^BVSP', ccy: 'BRL', stocks: ['PETR4.SA', 'VALE3.SA', 'ITUB4.SA', 'BBDC4.SA', 'ABEV3.SA', 'BBAS3.SA', 'WEGE3.SA', 'B3SA3.SA', 'RENT3.SA', 'SUZB3.SA'] },
];
