//! Four-vertex ground-cover cards in Wii U JP v208. The same two templates
//! can be drawn whole or as density-scaled prefixes of 4 × 4 spatial bins.

use super::buffer::SeadRandom;

pub(super) const CARDS_PER_TEMPLATE: usize = 576;
pub(super) const TRIANGLES: [u32; 6] = [0, 1, 2, 1, 2, 3];
pub(super) type Card = [[u8; 4]; 4];

/// The vertex shader's UNORM8 decode. Positions can cross the tile boundary.
pub(super) fn position([x, z, ..]: [u8; 4]) -> [f32; 2] {
    [x, z].map(|component| 2.0 * f32::from(component) / 255.0 - 0.5)
}

fn normal(random: &mut SeadRandom) -> f64 {
    let nonzero = |value: f32| if value == 0.0 { 0.5 } else { f64::from(value) };
    let radius = (-2.0 * nonzero(random.unit()).ln()).sqrt();
    radius * (std::f64::consts::TAU * nonzero(random.unit())).sin()
}

pub(super) fn templates() -> [Vec<Card>; 2] {
    let mut random = SeadRandom::new(0x6123_4567);
    let mut cluster_random = SeadRandom::new(0x9876_5432);
    let centers: [[f64; 2]; 8] = std::array::from_fn(|_| {
        [
            0.8 * normal(&mut cluster_random),
            0.8 * normal(&mut cluster_random),
        ]
    });
    [
        template(&mut random, &[[0.0; 2]], 1.0),
        template(&mut random, &centers, 0.2),
    ]
}

fn template(random: &mut SeadRandom, centers: &[[f64; 2]], sigma: f64) -> Vec<Card> {
    let mut occupied = [false; 128 * 128];
    let mut cards = Vec::with_capacity(CARDS_PER_TEMPLATE);
    while cards.len() < CARDS_PER_TEMPLATE {
        let [x, z] = centers[random.below(centers.len() as u32) as usize]
            .map(|center| 0.5 + 0.1875 * (center + sigma * normal(random)).clamp(-2.0, 2.0));
        let (sin, cos) = (std::f64::consts::TAU * f64::from(random.unit())).sin_cos();
        let card = [(0.2, 0), (0.55, 0), (0.2, 255), (0.55, 255)].map(|(u, v)| {
            let offset = 0.06 * (1.0 - 2.0 * u);
            [
                (255.0 * (x + cos * offset)) as u8,
                (255.0 * (z + sin * offset)) as u8,
                (255.0 * u) as u8,
                v,
            ]
        });
        let [first_x, first_z, ..] = card[0];
        let cell = usize::from(first_x & 127) + 128 * usize::from(first_z & 127);
        if !occupied[cell] {
            occupied[cell] = true;
            cards.push(card);
        }
    }
    cards
}

pub(super) fn bin([x, z, ..]: [u8; 4]) -> usize {
    let axis = |byte: u8| usize::from(byte.saturating_sub(64) / 32).min(3);
    let (x, z) = (axis(x), axis(z));
    (x & 1) | ((z & 1) << 1) | ((x & 2) << 1) | ((z & 2) << 2)
}

pub(super) fn binned(cards: &[Card]) -> [Vec<Card>; 16] {
    let mut bins: [Vec<Card>; 16] = Default::default();
    for &card in cards {
        bins[bin(card[0])].push(card);
    }
    bins
}

pub(super) fn visible_prefix(bin: &[Card], density: f32) -> &[Card] {
    &bin[..(bin.len() as f32 * density.clamp(0.0, 1.0)) as usize]
}

#[cfg(test)]
mod tests {
    use super::*;

    fn fingerprint(cards: impl IntoIterator<Item = Card>) -> u64 {
        cards
            .into_iter()
            .flatten()
            .flatten()
            .fold(0xcbf2_9ce4_8422_2325_u64, |hash, byte| {
                (hash ^ u64::from(byte)).wrapping_mul(0x100_0000_01b3)
            })
    }

    #[test]
    fn jp_v208_template_and_index_order() {
        let templates = templates();
        let expected = [
            (0x6f9f_7bc4_c566_7e65, 0xb40e_cfa3_2764_b525),
            (0xedd1_a5b8_3b49_0ba1, 0xae88_47f2_5cab_22a1),
        ];
        for (cards, (unordered, spatial)) in templates.iter().zip(expected) {
            assert_eq!(fingerprint(cards.iter().copied()), unordered);
            assert_eq!(fingerprint(binned(cards).into_iter().flatten()), spatial);
        }
        let bins = binned(&templates[1]);
        let blocker = visible_prefix(&bins[15], 0.8948826);
        assert_eq!(blocker.len(), 64);
        assert_eq!(blocker[0][0], [194, 165, 51, 0]);
    }
}
