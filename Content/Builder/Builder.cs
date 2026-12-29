/// <summary>
/// Entry point for your Content Builder project.
/// When run it builds your content according to the content collection.
/// </summary>
/// <remarks>
/// For more details regarding the Content Builder, see the MonoGame documentation:
///
///    https://docs.monogame.net/articles/getting_started/content_pipeline/content_builder_project.html
///
/// </remarks>

using System;
using System.Collections.Generic;
using System.IO;
using Microsoft.Xna.Framework.Content.Pipeline;
using MonoGame.Framework.Content.Pipeline.Builder;


// If you need to debug the content build process you can enable
// this, build your game, then attach the debugger when prompted.
//System.Diagnostics.Debugger.Launch();


var builder = new Builder();

// We depend on the build arguments from the command line which
// are typically passed from your game project build commands.
if (args.Length > 0)
    builder.Run(args);

else
{
    // NOTE: You could create your own ContentBuilderParams
    // and configure it and pass it to Run if you don't want
    // to depend on the caller passing the right arguments.

    // Calling this will just return the help message.
    builder.Run(new ContentBuilderParams { Mode = ContentBuilderMode.None });
}

return builder.FailedToBuild > 0 ? -1 : 0;


public class Builder : ContentBuilder
{
    public override IContentCollection GetContentCollection()
    {
        var content = new ContentCollection();

        // Only runtime assets enter the game bundle. Source Blender files and
        // original car exports remain available for future conversion.
        foreach (var name in new[] { "asphalt", "dirt", "grass", "decals", "metal", "foliage" })
        {
            var path = $"Tracks/drift-race-track/Runtime/{name}";
            content.Include(path + ".png", contentProcessor:
                new Microsoft.Xna.Framework.Content.Pipeline.Processors.TextureProcessor
                {
                    GenerateMipmaps = true,
                    ColorKeyEnabled = false,
                    PremultiplyAlpha = false
                });
            content.IncludeCopy(path + ".mesh", null);
        }
        content.IncludeCopy("Tracks/drift-race-track/Runtime/route.json", null);
        content.IncludeCopy("Tracks/drift-race-track/Runtime/surfaces.json", null);
        content.IncludeCopy("Tracks/drift-race-track/Runtime/collision.mesh", null);
        // Manifest-driven cars: every Runtime renderPart mesh, the manifest
        // and the texture atlas. All four cars ship their internal parts
        // (Motor, ESC, Receiver, Servo, Battery) as separate meshes.
        var cars = new[]
        {
            ("TT02", new[] { "Battery", "Chassis_Integrated", "ESC", "Motor", "Receiver", "Servo", "Wheel_Front_Left", "Wheel_Front_Right", "Wheel_Rear_Left", "Wheel_Rear_Right" }),
            ("FlyingFish", new[] { "Battery", "Chassis_Integrated", "ESC", "Motor", "Receiver", "Servo", "Wheel_Front_Left", "Wheel_Front_Right", "Wheel_Rear_Left", "Wheel_Rear_Right" }),
            ("M07Concept", new[] { "Battery", "Chassis_Integrated", "ESC", "Motor", "Receiver", "Servo", "Wheel_Front_Left", "Wheel_Front_Right", "Wheel_Rear_Left", "Wheel_Rear_Right" }),
            ("KyoshoFazerMk2Fz02", new[] { "Battery", "Chassis_Integrated", "ESC", "Motor", "Receiver", "Servo", "Wheel_Front_Left", "Wheel_Front_Right", "Wheel_Rear_Left", "Wheel_Rear_Right" }),
        };
        foreach (var (car, parts) in cars)
        {
            foreach (var name in parts)
                content.IncludeCopy($"Cars/{car}/Runtime/{name}.mesh", null);
            content.IncludeCopy($"Cars/{car}/Runtime/manifest.json", null);
            content.Include($"Cars/{car}/Runtime/car.png", contentProcessor:
                new Microsoft.Xna.Framework.Content.Pipeline.Processors.TextureProcessor
                {
                    GenerateMipmaps = true,
                    ColorKeyEnabled = false
                });
        }

        // Body shells from the catalogue (each with its own shell.json
        // manifest, adapted at runtime per car manifest data; not
        // referenced from car manifests, bound to no chassis) plus the
        // third-party license, embedded in the game bundle.
        content.IncludeCopy("BodyShells/catalog.json", null);
        foreach (var shell in DiscoverBodyShells())
        {
            content.IncludeCopy($"BodyShells/{shell}/Runtime/shell.mesh", null);
            content.IncludeCopy($"BodyShells/{shell}/Runtime/shell.json", null);
            content.Include($"BodyShells/{shell}/Runtime/shell.png",
                contentProcessor:
                new Microsoft.Xna.Framework.Content.Pipeline.Processors.TextureProcessor
                {
                    GenerateMipmaps = true,
                    ColorKeyEnabled = false
                });
        }
        content.IncludeCopy("LICENSE", null);
        // Classic official MonoGame splash (from the MonoGame templates),
        // shown as-is at startup; see LICENSE for attribution.
        content.Include("Splash/MonoGameSplash.png",
            contentProcessor:
            new Microsoft.Xna.Framework.Content.Pipeline.Processors.TextureProcessor
            {
                GenerateMipmaps = true,
                ColorKeyEnabled = false,
                PremultiplyAlpha = false
            });
        content.Include("Fonts/VegapunkTitle.spritefont");
        content.Include("Fonts/VegapunkMenu.spritefont");

        return content;
    }

    // Discover body shells from the asset tree: every
    // Assets/BodyShells/<Shell>/Runtime/shell.json is a shell with its
    // own manifest.  Falls back to the two original shells if the tree
    // cannot be located from the builder working directory.
    private static IEnumerable<string> DiscoverBodyShells()
    {
        var candidates = new List<string>();
        foreach (string start in new[]
                 { Directory.GetCurrentDirectory(), AppContext.BaseDirectory })
        {
            string? dir = start;
            for (int depth = 0; depth < 8 && dir != null; depth++)
            {
                candidates.Add(Path.Combine(dir, "Assets", "BodyShells"));
                candidates.Add(Path.Combine(
                    dir, "Content", "Assets", "BodyShells"));
                dir = Directory.GetParent(dir)?.FullName;
            }
        }
        foreach (string root in candidates)
        {
            if (!Directory.Exists(root))
                continue;
            var shells = new List<string>();
            foreach (string shellDir in Directory.GetDirectories(root))
            {
                if (File.Exists(Path.Combine(
                        shellDir, "Runtime", "shell.json")))
                    shells.Add(Path.GetFileName(shellDir));
            }
            if (shells.Count > 0)
            {
                shells.Sort(StringComparer.Ordinal);
                return shells;
            }
        }
        return new[] { "Audi90QuattroImsaGto", "Rx7VeilsideFortune" };
    }
}
