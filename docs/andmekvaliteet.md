# Andmekvaliteet

Kontroll on kahel tasandil. Vale fail ei jõua andmebaasi. Vigane üksikrida kas jäetakse välja või laaditakse koos loenduriga, sõltuvalt sellest, kas viga rikub rea tähenduse.

## Fail

Fail lükatakse tagasi, kui see on tühi, ei ole UTF-8, päis ei vasta lepingule või selles ei ole ühtegi andmerida. Katkine CSV (sulgemata jutumärk) katkestab kogu faili, sest järgmisi ridu ei saa usaldusväärselt eraldada. Tagasilükatud fail jääb kausta `data/inbox`, et seda saaks parandatult uuesti proovida. Sama sisu (SHA-256) teist korda ei laadita.

## Rida

Rida jääb välja ainult siis, kui kuu ei ole `YYYY-MM`, läbiotsimise aeg ei ole loetav, rida on tühi või veergude arv ei klapi. Need read ei ole ajateljele ega sündmusele asetatavad.

Ülejäänud probleemid jäävad reale külge ja loendatakse:

- Tühi kuriteo identifikaator on allika reegel, mitte viga. Antisocial behaviour ja osa muid kirjeid avaldatakse ilma ID-ta. Kuritegude arv hoiab rea alles. Süüdistuse määr ja menetluse aeg kasutavad ainult identifikaatoriga kuritegusid, nagu küsimus küsib.
- Puuduv või poolik koordinaat jääb tühjaks. Kuritegu ise on endiselt kehtiv, asukoht on anonümiseerimise või puuduva punkti tõttu tühi.
- Vahemikust väljas koordinaat tühjendatakse, et katkine arv ei moonutaks hilisemat kaardistust.
- Tühi kuriteoliik, menetlustulemus või läbiotsimise eesmärk jääb reale ja läheb aruandes eraldi ämbrisse `(puudub)`.

Sama loogiline rida jäetakse `row_hash` tõttu vahele. Tühikud rea otstes lõigatakse enne räsi. Nii ei loe kuine kordus ega allikas korduv rida kuritegu kaks korda.

Linnaosa loetakse LSOA nimest, mille lõpus on kood kujul `018A`. Kui muster ei sobi, jääb alles terve nimi.


## Profiil

Allikas: Andmebaasi laaditud read.

### Mahud

- Kuriteod: 2596467 rida, 2014-06-01 kuni 2017-05-01
- Menetlustulemused: 1792406 rida, 2014-06-01 kuni 2017-05-01
- Läbiotsimised: 290858 rida, 2015-03-02 18:40:00+02:00 kuni 2017-05-01 01:40:00+03:00
- Tühi kuriteo ID tänavafailis: 386203 (14.9%)
- Puuduv koordinaat tänavafailis: 33859 (1.3%)
- Tühi kuriteoliik: 0
- LSOA nimi sobib linnaosa mustriga: 2562608 / 2562608
- Tühi kuriteo ID menetlustulemustes: 0
- Tühi menetlustulemuse liik: 0
- Tühi läbiotsimise tulemus: 0
- Tühi läbiotsimise eesmärk: 82874

### Menetlustulemuse liigid

- Investigation complete; no suspect identified: 1245712
- Suspect charged: 227492
- Offender given a caution: 67230
- Offender given a drugs possession warning: 43775
- Offender sent to prison: 35546
- Defendant found not guilty: 31356
- Offender given community sentence: 28261
- Local resolution: 22774
- Offender given penalty notice: 21811
- Offender fined: 20729
- Offender given suspended prison sentence: 16218
- Offender given conditional discharge: 11624
- Court case unable to proceed: 9966
- Offender otherwise dealt with: 3030
- Offender ordered to pay compensation: 1923
- Unable to prosecute suspect: 1807
- Offender deprived of property: 1512
- Suspect charged as part of another case: 784
- Offender given absolute discharge: 374
- Formal action is not in the public interest: 234
- Defendant sent to Crown Court: 231
- Further investigation is not in the public interest: 14
- Action to be taken by another organisation: 3

### Läbiotsimise tulemused

- Nothing found - no further action: 197991
- Suspect arrested: 57869
- Offender given drugs possession warning: 25156
- Offender given penalty notice: 5388
- Local resolution: 2186
- Suspect summonsed to court: 1877
- Offender cautioned: 334
- Article found - Detailed outcome unavailable: 57

### Läbiotsimise eesmärgid

- Controlled drugs: 129912
- (tühi): 82874
- Articles for use in criminal damage: 74170
- Firearms: 2004
- Stolen goods: 944
- Anything to threaten or harm anyone: 563
- Article for use in theft: 281
- Offensive weapons: 105
- Evidence of offences under the Act: 3
- Fireworks: 2

### Süüdistus ja vahistamine

Süüdistuseks loetakse ainult need menetlustulemused, mille tekst ütleb, et süüdistus esitati. Kohtu hilisemad tulemused (vangistus, trahv, tingimisi karistus) ei ole süüdistuse esitamine ja jäävad määrast välja, sest selles väljavõttes on süüdistusel oma liik.

- Kasutatud süüdistuse liigid: Suspect charged, Suspect charged as part of another case
- Väljavõttes sõnaga charge: Suspect charged, Suspect charged as part of another case
- Kasutatud vahistamise tulemused: Suspect arrested
- Väljavõttes sõnaga arrest: Suspect arrested

### Viimane import

- london-outcomes.csv: success, loetud 1947050, laaditud 1792406, tagasi 0, duplikaadid 154644
- london-stop-and-search.csv: success, loetud 302623, laaditud 290858, tagasi 0, duplikaadid 11765
- london-street.csv: success, loetud 2946479, laaditud 2596467, tagasi 0, duplikaadid 350012

### Kvaliteediloendurid viimases laadimises

Loendur käib kõigi loetud ridade kohta enne duplikaatide eemaldamist ja liidab failid kokku. Tabeli mahud ülal on alles jäänud read.

- Tühi kuriteo identifikaator (info): 708264
- Puuduvad koordinaadid (info): 258626
- Tühi läbiotsimise eesmärk (warning): 86467
- Menetlustulemuse identifikaatorit ei ole tänavafailis (info): 24032
- Menetlustulemus on varasem kui kuriteo kuu (warning): 832
