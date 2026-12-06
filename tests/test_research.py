from research import generate, simulation, benchmark, security_experiments


def test_generator_seed_and_schema():
    first=generate(1000,42)
    second=generate(1000,42)
    assert first.equals(second)
    assert first.column_names==['identifier','category','timestamp','value','text']
    assert len(set(first['identifier'].to_pylist()))==1000
    assert not first.equals(generate(1000,43))
    uniform=generate(10000,42,'uniform','normal')
    assert uniform.num_rows==10000


def test_real_benchmark_and_attack_checks():
    results=benchmark(1)
    assert len(results['rows'])==5
    for row in results['rows']:
        assert row['encrypt_mbps']>0 and row['decrypt_mbps']>0
        if row['authenticated']: assert row['overhead_bytes']==28
    attacks=security_experiments()
    assert all(c['passed'] for c in attacks['integrity'])
    assert attacks['frequency'][0]['recovered_percent']>attacks['frequency'][1]['recovered_percent']
    assert abs(attacks['privacy'][0]['mean_absolute_error']-10)<.2
