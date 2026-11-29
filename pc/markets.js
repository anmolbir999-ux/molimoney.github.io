/* Markets the PC trainer can trade (capital = paper money per account, ≈ US$100,000 in the local currency, so every
 * market can buy a sensible number of shares – ₩1,000,000 was too little to buy most Korean stocks): the main index (Yahoo symbol) and ~25 of each country's largest companies.
 * Which countries are traded is chosen in the web page (http://localhost:8765) and saved in moli-data/settings.json.
 * Symbols Yahoo stops serving are skipped automatically (see errors.txt). Add or remove freely. */
const S = (suffix, list) => list.split(' ').map((x) => x + suffix);
module.exports = [
  { id: 'india', name: 'India (NSE)', index: '^NSEI', ccy: 'INR', capital: 8500000, stocks: S('.NS', 'RELIANCE TCS HDFCBANK ICICIBANK INFY ITC LT SBIN BHARTIARTL KOTAKBANK AXISBANK HINDUNILVR BAJFINANCE MARUTI SUNPHARMA M&M HCLTECH NTPC TITAN ULTRACEMCO ASIANPAINT POWERGRID ONGC TATASTEEL WIPRO') },
  { id: 'usa', name: 'USA (New York – NYSE/Nasdaq)', index: '^GSPC', ccy: 'USD', capital: 100000, stocks: S('', 'AAPL MSFT NVDA AMZN GOOGL META BRK-B AVGO TSLA JPM LLY V UNH XOM MA JNJ WMT PG HD COST ORCL ABBV BAC KO NFLX') },
  { id: 'japan', name: 'Japan (Tokyo)', index: '^N225', ccy: 'JPY', capital: 15000000, stocks: S('.T', '7203 6758 9984 8306 6861 9432 8035 4063 6098 7974 9983 8058 8001 6501 4502 6902 7267 8316 9433 4568 6367 8766 7741 6981 4519') },
  { id: 'uk', name: 'UK (London)', index: '^FTSE', ccy: 'GBP', capital: 80000, stocks: S('.L', 'SHEL AZN HSBA ULVR BP GSK RIO BATS LSEG DGE REL NG BARC LLOY RKT CPG GLEN AAL TSCO VOD PRU BA IMB LGEN SSE') },
  { id: 'germany', name: 'Germany (Xetra)', index: '^GDAXI', ccy: 'EUR', capital: 95000, stocks: S('.DE', 'SAP SIE ALV DTE MBG BMW BAS MUV2 IFX ADS AIR DBK DB1 RWE EOAN VOW3 BAYN HEN3 DHL MRK SHL BEI CON HNR1 FRE') },
  { id: 'france', name: 'France (Paris)', index: '^FCHI', ccy: 'EUR', capital: 95000, stocks: S('.PA', 'MC OR TTE SAN AIR BNP SU AI RMS EL CS DG SAF KER ACA GLE ORA ENGI CAP RI VIE BN STLAP SGO LR') },
  { id: 'switzerland', name: 'Switzerland (Zurich)', index: '^SSMI', ccy: 'CHF', capital: 90000, stocks: S('.SW', 'NESN NOVN RO UBSG ZURN ABBN CFR SIKA LONN GIVN SREN ALC SLHN PGHN SCMN GEBN SOON LOGN KNIN SGSN UHR BAER HOLN STMN TEMN') },
  { id: 'hongkong', name: 'Hong Kong', index: '^HSI', ccy: 'HKD', capital: 780000, stocks: S('.HK', '0700 9988 0005 1299 0941 3690 0388 2318 0883 1810 0939 1398 3988 0016 0001 0002 0003 0066 0027 1928 2020 0857 0386 0688 9618') },
  { id: 'china', name: 'China (Shanghai)', index: '000001.SS', ccy: 'CNY', capital: 720000, stocks: S('.SS', '600519 601398 600036 601318 600900 601988 600276 601166 600030 601857 600028 601288 601628 600887 601012 600309 603288 600104 601088 600048 601888 600031 600585 601328 601668') },
  { id: 'korea', name: 'South Korea (Seoul)', index: '^KS11', ccy: 'KRW', capital: 140000000, stocks: S('.KS', '005930 000660 035420 005380 051910 006400 035720 068270 105560 055550 000270 012330 028260 207940 066570 003550 096770 017670 034730 015760 032830 086790 009150 010130 018260') },
  { id: 'australia', name: 'Australia (Sydney)', index: '^AXJO', ccy: 'AUD', capital: 155000, stocks: S('.AX', 'BHP CBA CSL NAB WBC ANZ WES MQG WOW TLS FMG RIO GMG TCL WDS ALL REA COL STO QBE SUN JHX XRO RMD SHL') },
  { id: 'singapore', name: 'Singapore', index: '^STI', ccy: 'SGD', capital: 135000, stocks: S('.SI', 'D05 O39 U11 Z74 C38U A17U F34 C6L G13 Y92 BN4 S68 S63 C09 U96 H78 V03 M44U N2IU ME8U J36 S58 BS6 U14 AJBU') },
  { id: 'canada', name: 'Canada (Toronto)', index: '^GSPTSE', ccy: 'CAD', capital: 140000, stocks: S('.TO', 'RY TD SHOP ENB CNR BMO BNS CP TRI SU CNQ BCE ATD MFC CM TRP NTR WCN BN FTS CSU SLF IMO CVE POW') },
  { id: 'brazil', name: 'Brazil (São Paulo)', index: '^BVSP', ccy: 'BRL', capital: 550000, stocks: S('.SA', 'PETR4 VALE3 ITUB4 BBDC4 ABEV3 BBAS3 WEGE3 B3SA3 RENT3 SUZB3 PETR3 BBSE3 RADL3 RDOR3 EQTL3 PRIO3 CMIG4 ITSA4 BPAC11 GGBR4 LREN3 VIVT3 SBSP3 CSAN3 HAPV3') },
];
