//! Read only the authored DrawStone objects from vege.bvege.
//! Other vegetation objects contain float buffers that the shared AAMP
//! reader attempts to decode even when the caller only needs geo_set.

use std::collections::BTreeMap;

use asset_format::grass::{DrawStoneProfile, DrawStoneProfiles};
use roead::aamp::Name;

pub(super) fn parse(data: &[u8]) -> Option<DrawStoneProfiles> {
    let reader = Archive(data);
    if reader.bytes::<4>(0)? != *b"AAMP" || reader.u32(4)? != 2 || reader.u32(8)? & 3 != 3 {
        return None;
    }
    let root = 0x30 + reader.u32(0x14)? as usize;
    let material = reader.entry(root, 8, 8, "tera_mat")?;
    let mapping = reader.value(material, "geo_id", 13)?;
    let count = reader.u32(mapping.checked_sub(4)?)? as usize;
    if !(1..=128).contains(&count) {
        return None;
    }
    let material_profiles = (0..count)
        .map(|i| reader.u32(mapping + i * 4).map(|n| n as i32))
        .collect::<Option<Vec<_>>>()?;
    let mut profiles = BTreeMap::new();
    for index in 0..32_u8 {
        let Some(list) = reader.entry(root, 4, 12, &format!("geo_set_{index:03}")) else {
            continue;
        };
        let info = reader.entry(list, 8, 8, "info")?;
        let float = |key| reader.u32(reader.value(info, key, 1)?).map(f32::from_bits);
        let int = |key| reader.u32(reader.value(info, key, 2)?);
        let color = |key| {
            let address = reader.value(info, key, 6)?;
            let channel = |i| reader.u32(address + i).map(f32::from_bits);
            Some([channel(0)?, channel(4)?, channel(8)?])
        };
        let size = float("size")?;
        profiles.insert(
            index,
            DrawStoneProfile {
                atlas_layer: int("tex_id")?,
                shape: [
                    float("tera_nrm0")?,
                    1.5 * float("tera_nrm1")?,
                    float("spike")?,
                ],
                size: [size, size * float("aspect")?, float("y_pos")?],
                color_scale: color("col_width")?,
                color_bias: color("col")?,
                gloss_scale: float("spec_mask")?,
                density_range: [float("density_min")?, float("density_max")?],
                density_type: int("density_type")? as i32,
            },
        );
    }
    (!profiles.is_empty()).then_some(DrawStoneProfiles {
        material_profiles,
        profiles,
    })
}

struct Archive<'a>(&'a [u8]);

impl Archive<'_> {
    fn bytes<const N: usize>(&self, offset: usize) -> Option<[u8; N]> {
        self.0.get(offset..offset + N)?.try_into().ok()
    }

    fn u32(&self, offset: usize) -> Option<u32> {
        self.bytes(offset).map(u32::from_le_bytes)
    }

    fn entry(&self, parent: usize, field: usize, stride: usize, name: &str) -> Option<usize> {
        let table = parent + 4 * usize::from(u16::from_le_bytes(self.bytes(parent + field)?));
        let count = usize::from(u16::from_le_bytes(self.bytes(parent + field + 2)?));
        self.0.get(table..table + count * stride)?;
        let hash = Name::from(name).hash();
        (0..count)
            .map(|i| table + i * stride)
            .find(|&at| self.u32(at) == Some(hash))
    }

    fn value(&self, object: usize, name: &str, kind: u8) -> Option<usize> {
        let param = self.entry(object, 4, 8, name)?;
        let offset_and_type = self.u32(param + 4)?;
        if offset_and_type >> 24 != u32::from(kind) {
            return None;
        }
        Some(param + 4 * (offset_and_type & 0x00ff_ffff) as usize)
    }
}
