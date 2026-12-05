use crate::ReconstructionError;

#[derive(Clone, Copy, Debug, Default, Eq, PartialEq)]
pub enum ProviderPreference {
    #[default]
    Auto,
    Cpu,
    CoreMl,
    DirectMl,
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum Provider {
    Cpu,
    CoreMl,
    DirectMl,
}

#[derive(Clone, Debug, Eq, PartialEq)]
pub struct ProviderFallback {
    pub attempted: Provider,
    pub reason: String,
}

impl ProviderPreference {
    pub(crate) fn preferred(self, platform: &str) -> Provider {
        match (self, platform) {
            (Self::CoreMl, _) | (Self::Auto, "macos") => Provider::CoreMl,
            (Self::DirectMl, _) | (Self::Auto, "windows") => Provider::DirectMl,
            _ => Provider::Cpu,
        }
    }
}

pub(crate) struct ProviderSession<S> {
    session: S,
    pub(crate) provider: Provider,
    pub(crate) fallback: Option<ProviderFallback>,
}

impl<S> ProviderSession<S> {
    pub(crate) fn open(
        preferred: Provider,
        mut open: impl FnMut(Provider) -> Result<S, ReconstructionError>,
    ) -> Result<Self, ReconstructionError> {
        match open(preferred) {
            Ok(session) => Ok(Self {
                session,
                provider: preferred,
                fallback: None,
            }),
            Err(error) if preferred != Provider::Cpu => Ok(Self {
                session: open(Provider::Cpu)?,
                provider: Provider::Cpu,
                fallback: Some(ProviderFallback {
                    attempted: preferred,
                    reason: error.to_string(),
                }),
            }),
            Err(error) => Err(error),
        }
    }

    pub(crate) fn run(
        &mut self,
        open: impl FnOnce(Provider) -> Result<S, ReconstructionError>,
        mut run: impl FnMut(&mut S) -> Result<(), ReconstructionError>,
    ) -> Result<(), ReconstructionError> {
        match run(&mut self.session) {
            Err(error) if self.provider != Provider::Cpu => {
                self.session = open(Provider::Cpu)?;
                self.fallback = Some(ProviderFallback {
                    attempted: self.provider,
                    reason: error.to_string(),
                });
                self.provider = Provider::Cpu;
                run(&mut self.session)
            }
            result => result,
        }
    }
}

#[cfg(test)]
#[path = "../tests/unit/provider.rs"]
mod tests;
