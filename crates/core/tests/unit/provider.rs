use super::*;

#[test]
fn automatic_provider_depends_on_platform() {
    assert_eq!(
        ProviderPreference::Auto.preferred("windows"),
        Provider::DirectMl
    );
    assert_eq!(
        ProviderPreference::Auto.preferred("macos"),
        Provider::CoreMl
    );
    assert_eq!(ProviderPreference::Auto.preferred("linux"), Provider::Cpu);
    assert_eq!(ProviderPreference::Cpu.preferred("macos"), Provider::Cpu);
    assert_eq!(
        ProviderPreference::CoreMl.preferred("windows"),
        Provider::CoreMl
    );
    assert_eq!(
        ProviderPreference::DirectMl.preferred("macos"),
        Provider::DirectMl
    );
}

#[test]
fn unavailable_accelerator_falls_back_when_opening() {
    let mut opened = Vec::new();
    let state = ProviderSession::open(Provider::DirectMl, |provider| {
        opened.push(provider);
        if provider == Provider::DirectMl {
            Err(ReconstructionError::Runtime("unavailable".into()))
        } else {
            Ok(provider)
        }
    })
    .unwrap();
    assert_eq!(opened, [Provider::DirectMl, Provider::Cpu]);
    assert_eq!(state.provider, Provider::Cpu);
    assert_eq!(state.fallback.unwrap().attempted, Provider::DirectMl);
}

#[test]
fn retries_only_the_failed_segment_and_keeps_cpu_for_future_segments() {
    let mut state = ProviderSession::open(Provider::CoreMl, Ok).unwrap();
    let mut ran = Vec::new();
    let mut opened = Vec::new();
    for segment in 0..3 {
        state
            .run(
                |provider| {
                    opened.push(provider);
                    Ok(provider)
                },
                |provider| {
                    ran.push((segment, *provider));
                    if segment == 1 && *provider == Provider::CoreMl {
                        Err(ReconstructionError::Inference("failed segment".into()))
                    } else {
                        Ok(())
                    }
                },
            )
            .unwrap();
    }
    assert_eq!(opened, [Provider::Cpu]);
    assert_eq!(
        ran,
        [
            (0, Provider::CoreMl),
            (1, Provider::CoreMl),
            (1, Provider::Cpu),
            (2, Provider::Cpu)
        ]
    );
    assert_eq!(state.fallback.as_ref().unwrap().attempted, Provider::CoreMl);

    assert!(matches!(
        state.run(
            |_| panic!("CPU must not reopen"),
            |_| Err(ReconstructionError::Inference("CPU failed".into()))
        ),
        Err(ReconstructionError::Inference(_))
    ));
}
